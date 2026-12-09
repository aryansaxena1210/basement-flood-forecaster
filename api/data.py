import csv
import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from api import settings
from src.features.build_features import load_daily as load_daily_frame

COLUMNS = ["complaint_count", "prcp_in", "is_spike"]


class StaleDataError(Exception):

    def __init__(self, message: str, last_date: dt.date):
        super().__init__(message)
        self.last_date = last_date


@dataclass
class DailyData:
    path: Path
    is_sample: bool
    loaded_at: dt.datetime
    frame: pd.DataFrame
    baseline_by_month: Dict[int, float]

    @property
    def first_date(self) -> dt.date:
        return self.frame.index[0].date()

    @property
    def last_date(self) -> dt.date:
        return self.frame.index[-1].date()

    def baseline(self, day: dt.date) -> float:
        return self.baseline_by_month[day.month]

    def count_on(self, day: dt.date) -> Optional[int]:
        ts = pd.Timestamp(day)
        return int(self.frame.at[ts, "complaint_count"]) if ts in self.frame.index else None

    def rain_on(self, day: dt.date) -> Optional[float]:
        ts = pd.Timestamp(day)
        if ts not in self.frame.index or pd.isna(self.frame.at[ts, "prcp_in"]):
            return None
        return float(self.frame.at[ts, "prcp_in"])

    def relative_path(self) -> str:
        try:
            return self.path.resolve().relative_to(settings.REPO_ROOT).as_posix()
        except ValueError:
            return str(self.path)

    def live_frame(self, issue: dt.date) -> Tuple[pd.DataFrame, List[dt.date], dt.date]:
        yesterday = issue - dt.timedelta(days=1)
        if self.last_date >= yesterday:
            return self.frame.loc[: pd.Timestamp(yesterday)], [], yesterday

        gap = pd.date_range(self.last_date + dt.timedelta(days=1), yesterday, freq="D")
        if len(gap) > settings.LIVE_GAP_MAX_DAYS:
            raise StaleDataError(
                f"daily.csv ends {self.last_date}, but a live forecast needs data through {yesterday}. "
                "Refresh the data, or replay a past date.",
                self.last_date,
            )
        counts = read_raw_311(settings.RAW_311_JSON)
        if not counts or max(counts) < yesterday:
            raise StaleDataError(
                f"daily.csv ends {self.last_date} and the 311 download doesn't reach {yesterday}. Refresh the data.",
                self.last_date,
            )
        rain = read_raw_noaa(settings.RAW_NOAA_FILES)
        dry = [d.date() for d in gap if d.date() not in rain]
        extra = pd.DataFrame(
            {
                "complaint_count": [counts.get(d.date(), 0) for d in gap],
                "prcp_in": [rain.get(d.date(), float("nan")) for d in gap],
                "is_spike": 0,
            },
            index=gap,
        )
        return pd.concat([self.frame, extra]), dry, yesterday


def default_path() -> Path:
    return settings.DAILY_CSV if settings.DAILY_CSV.exists() else settings.SAMPLE_CSV


def load_data(path: Optional[Path] = None, now: Optional[dt.datetime] = None) -> DailyData:
    path = Path(path) if path else default_path()
    frame = load_daily_frame(path)
    missing = [c for c in COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"{path} is missing columns {missing} (docs/data_contract.md)")
    by_month = frame.groupby(frame.index.month)["complaint_count"].median()
    return DailyData(
        path=path,
        is_sample=path.resolve() == settings.SAMPLE_CSV.resolve(),
        loaded_at=now or dt.datetime.now(dt.timezone.utc),
        frame=frame,
        baseline_by_month={int(m): float(v) for m, v in by_month.items()},
    )


def load_flood_events(path: Path = settings.FLOOD_EVENTS_CSV) -> List[dict]:
    if not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return [{k: (v if v != "" else None) for k, v in row.items()} for row in csv.DictReader(f)]


def read_raw_311(path: Path) -> Dict[dt.date, int]:
    if not Path(path).exists():
        return {}
    with open(path) as f:
        return {dt.date.fromisoformat(r["day"][:10]): int(r["n"]) for r in json.load(f)}


def read_raw_noaa(paths: List[Path]) -> Dict[dt.date, float]:
    rain: Dict[dt.date, float] = {}
    for path in paths:
        if not Path(path).exists():
            continue
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                if r.get("PRCP", "") != "":
                    d = dt.date.fromisoformat(r["DATE"])
                    rain[d] = max(rain.get(d, 0.0), float(r["PRCP"]))
    return rain
