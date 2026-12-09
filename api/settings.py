from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

DAILY_CSV = REPO_ROOT / "data" / "processed" / "daily.csv"
SAMPLE_CSV = REPO_ROOT / "data" / "sample" / "daily_sample.csv"
FLOOD_EVENTS_CSV = REPO_ROOT / "data" / "labels" / "flood_events.csv"
MODEL_DIR = REPO_ROOT / "models" / "best_model"
DASHBOARD_HTML = REPO_ROOT / "dashboard" / "index.html"

RAW_311_JSON = REPO_ROOT / "data" / "raw" / "311" / "daily_counts_2018_now.json"
RAW_NOAA_FILES = [
    REPO_ROOT / "data" / "raw" / "noaa" / "ohare_2018_now.csv",
    REPO_ROOT / "data" / "raw" / "noaa" / "midway_2018_now.csv",
]
LIVE_GAP_MAX_DAYS = 10

REFRESH_SCRIPTS = ["src/data/fetch_311.py", "src/data/fetch_noaa.py", "src/data/build_daily.py"]
REFRESH_TIMEOUT_SECONDS = 300
FORECAST_TIMEOUT_SECONDS = 20

TIMEZONE = "America/Chicago"

#Forecast shape
HORIZON_DAYS = 2  #decision 1: tomorrow and the day after
HISTORY_DEFAULT_DAYS = 90
HISTORY_MAX_DAYS = 3000  #the whole real file is about 2,800 days

#Risk level, decided from predicted_calls: PLACEHOLDERS
try:
    from src.data.flood_events import FLOOD_CUTOFF as HIGH_RISK_CALLS
except ImportError:
    HIGH_RISK_CALLS = 100
MEDIUM_RISK_CALLS = 30

#Dollar amount assumptions
SHARE_OF_COMPLAINTS = 0.05
REVENUE_PER_JOB_USD = 4000.0
JOBS_PER_CREW_PER_DAY = 2
CREW_SIZE = 2
SHIFT_HOURS = 10
HOURLY_WAGE_USD = 22.0
OVERTIME_MULTIPLIER = 1.5
MAX_EXTRA_CREWS = 6

#Browser access
CORS_ORIGINS = ["*"]
