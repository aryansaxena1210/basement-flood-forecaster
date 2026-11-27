"""Build rainfall and calendar features from the daily complaint data.

Run from the project folder with:
    python src/features/build_features.py

Use --input data/sample/daily_sample.csv to test with the synthetic sample.
"""

import argparse
import csv
import math
from datetime import date, timedelta
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "processed" / "daily.csv"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "processed" / "features.csv"
REQUIRED_COLUMNS = ("date", "complaint_count", "prcp_in", "is_spike")
OUTPUT_COLUMNS = (
    "date",
    "rain_1d_in",
    "rain_3d_in",
    "rain_7d_in",
    "rain_14d_in",
    "month",
    "day_of_year",
    "complaint_count",
    "is_spike",
)
RAIN_WINDOWS = (1, 3, 7, 14)
DailyRow = tuple[date, int, float | None, int]


def parse_number(value: str, column: str, row_number: int) -> float:
    """Convert a CSV value to a finite number or explain the bad row."""
    try:
        number = float(value)
    except ValueError as error:
        raise ValueError(
            f"Invalid {column} value on CSV row {row_number}: {value!r}"
        ) from error
    if not math.isfinite(number):
        raise ValueError(
            f"{column} must be a finite number on CSV row {row_number}."
        )
    return number


def load_daily_data(input_path: Path) -> list[DailyRow]:
    """Read the daily CSV and check its dates and values."""
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    daily: list[DailyRow] = []
    with input_path.open(newline="", encoding="utf-8-sig") as input_file:
        reader = csv.DictReader(input_file)
        if reader.fieldnames is None:
            raise ValueError("Input file is empty or has no header row.")
        missing_columns = [
            column for column in REQUIRED_COLUMNS if column not in reader.fieldnames
        ]
        if missing_columns:
            raise ValueError(
                "Input file is missing required columns: "
                + ", ".join(missing_columns)
            )

        previous_date: date | None = None
        for row_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"Too many values on CSV row {row_number}.")

            date_text = (row["date"] or "").strip()
            try:
                row_date = date.fromisoformat(date_text)
            except ValueError as error:
                raise ValueError(
                    f"Invalid date on CSV row {row_number}: {date_text!r}"
                ) from error
            if row_date.isoformat() != date_text:
                raise ValueError(
                    f"Date must use YYYY-MM-DD format on CSV row {row_number}."
                )
            if previous_date is not None:
                if row_date <= previous_date:
                    raise ValueError("Input dates must be unique and in ascending order.")
                if row_date - previous_date != timedelta(days=1):
                    raise ValueError(
                        "Input must have exactly one row for every calendar day."
                    )

            count_text = (row["complaint_count"] or "").strip()
            count_value = parse_number(count_text, "complaint_count", row_number)
            if count_value < 0 or not count_value.is_integer():
                raise ValueError(
                    "complaint_count must be a nonnegative whole number "
                    f"on CSV row {row_number}."
                )

            rain_text = (row["prcp_in"] or "").strip()
            rain_value = (
                parse_number(rain_text, "prcp_in", row_number)
                if rain_text
                else None
            )
            if rain_value is not None and rain_value < 0:
                raise ValueError(
                    f"Rainfall cannot be negative on CSV row {row_number}."
                )

            spike_text = (row["is_spike"] or "").strip()
            spike_value = parse_number(spike_text, "is_spike", row_number)
            if spike_value not in (0, 1):
                raise ValueError(
                    f"is_spike must be 0 or 1 on CSV row {row_number}."
                )

            daily.append(
                (row_date, int(count_value), rain_value, int(spike_value))
            )
            previous_date = row_date

    if not daily:
        raise ValueError("Input file has no daily rows.")
    return daily


def build_features(daily: list[DailyRow]) -> list[list[str | int | float | None]]:
    """Make rainfall totals and calendar features for each target date."""
    output: list[list[str | int | float | None]] = []
    rain_values = [row[2] for row in daily]

    for index, (row_date, complaint_count, _rain, is_spike) in enumerate(daily):
        rain_totals: list[float | None] = []
        for window in RAIN_WINDOWS:
            start = index - window + 1
            window_values = rain_values[start : index + 1] if start >= 0 else []
            if len(window_values) != window or any(
                value is None for value in window_values
            ):
                rain_totals.append(None)
            else:
                rain_totals.append(sum(value for value in window_values if value is not None))

        output.append(
            [
                row_date.isoformat(),
                *rain_totals,
                row_date.month,
                row_date.timetuple().tm_yday,
                complaint_count,
                is_spike,
            ]
        )
    return output


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build rainfall and calendar features from a daily CSV."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help=f"Daily input CSV (default: {DEFAULT_INPUT})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Feature output CSV (default: {DEFAULT_OUTPUT})",
    )
    args = parser.parse_args()

    input_path = args.input.resolve()
    output_path = args.output.resolve()
    if input_path == output_path:
        parser.error("Input and output paths must be different.")

    try:
        daily = load_daily_data(input_path)
        features = build_features(daily)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", newline="", encoding="utf-8") as output_file:
            writer = csv.writer(output_file)
            writer.writerow(OUTPUT_COLUMNS)
            writer.writerows(features)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))

    print(f"Wrote {len(features)} rows to {output_path}")


if __name__ == "__main__":
    main()
