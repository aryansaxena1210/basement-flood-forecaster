import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

# National Weather Service API for Chicago O'Hare
URL = "https://api.weather.gov/gridpoints/LOT/66,77"

headers = {
    "User-Agent": "coms5730-class-project (student academic project)",
    "Accept": "application/geo+json"
}

chicago_time = ZoneInfo("America/Chicago")

DURATION = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?$")


def duration_hours(text):
    match = DURATION.match(text)
    if not match or not any(match.groups()):
        raise ValueError(f"unexpected NWS duration: {text}")
    days, hours, minutes = (int(g) if g else 0 for g in match.groups())
    return days * 24 + hours + minutes / 60


def fetch_rainfall(timeout=30):
    response = requests.get(URL, headers=headers, timeout=timeout)
    response.raise_for_status()
    return response.json()["properties"]["quantitativePrecipitation"]["values"]


def daily_totals(values):
    # Store daily rainfall totals
    daily_rainfall = {}

    for period in values:

        if period["value"] is None:
            continue

        # Example: 2026-11-04T06:00:00+00:00/PT6H
        start_text, duration_text = period["validTime"].split("/")

        start_time = datetime.fromisoformat(start_text)
        hours = duration_hours(duration_text)

        end_time = start_time + timedelta(hours=hours)

        # Convert forecast period into Chicago time
        start_local = start_time.astimezone(chicago_time)
        end_local = end_time.astimezone(chicago_time)

        # Convert millimeters to inches
        rain_inches = period["value"] / 25.4

        # Split periods that cross midnight
        current_time = start_local

        while current_time < end_local:

            next_midnight = datetime.combine(
                current_time.date() + timedelta(days=1),
                datetime.min.time(),
                tzinfo=chicago_time
            )

            segment_end = min(next_midnight, end_local)

            segment_hours = (
                segment_end.astimezone(ZoneInfo("UTC"))
                - current_time.astimezone(ZoneInfo("UTC"))
            ).total_seconds() / 3600

            total_hours = (
                end_local.astimezone(ZoneInfo("UTC"))
                - start_local.astimezone(ZoneInfo("UTC"))
            ).total_seconds() / 3600

            segment_rain = rain_inches * segment_hours / total_hours

            day = current_time.date()

            if day not in daily_rainfall:
                daily_rainfall[day] = 0

            daily_rainfall[day] += segment_rain

            current_time = segment_end

    return daily_rainfall


def daily_rain_forecast(today=None, days=3, timeout=30):
    today = today or datetime.now(chicago_time).date()
    totals = daily_totals(fetch_rainfall(timeout))
    return {
        day: round(inches, 3)
        for day, inches in sorted(totals.items())
        if today <= day < today + timedelta(days=days)
    }


if __name__ == "__main__":
    print("NWS Daily Rainfall Forecast (Chicago)")
    print("-------------------------------------")

    for day, inches in daily_rain_forecast().items():
        print(day, ":", inches, "inches")
