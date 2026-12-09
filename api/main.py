import datetime as dt
import json
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import ValidationError

from api import settings
from api.data import StaleDataError
from api.schemas import (
    BusinessAssumptions,
    FloodEvent,
    ForecastResponse,
    HealthResponse,
    HistoryDay,
    RefreshResponse,
    WhatIfRequest,
    WhatIfResponse,
)
from api.service import ForecastService, ReplayRangeError, build_service, refresh_data


@lru_cache(maxsize=1)
def get_service() -> ForecastService:
    return build_service()


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_service()
    yield


app = FastAPI(
    title="Basement Flood Forecaster API",
    version="1.0.0",
    description="Expected basement-flooding complaints in Chicago for the next 2 days, and what they mean "
    "for a cleanup company's crews. Dashboard at /. Contract: docs/api_contract.md.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

ENDPOINTS = [
    "GET /forecast?as_of=YYYY-MM-DD",
    "POST /forecast/what-if",
    "GET /history?days=90",
    "GET /events",
    "GET /health",
    "POST /refresh",
]


@app.get("/", include_in_schema=False)
def dashboard():
    if settings.DASHBOARD_HTML.exists():
        return FileResponse(settings.DASHBOARD_HTML, media_type="text/html")
    return api_index()


@app.get("/api", include_in_schema=False)
def api_index():
    return {"name": "Basement Flood Forecaster API", "docs": "/docs", "endpoints": ENDPOINTS}


@app.get("/health", response_model=HealthResponse)
def health():
    return get_service().health()


def assumptions_from(**overrides) -> BusinessAssumptions:
    try:
        return BusinessAssumptions(**{k: v for k, v in overrides.items() if v is not None})
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=json.loads(e.json()))


@app.get("/forecast", response_model=ForecastResponse)
def forecast(
    as_of: Optional[dt.date] = Query(None, description="Replay a past date. Empty = live forecast for today."),
    share_of_complaints: Optional[float] = None,
    revenue_per_job_usd: Optional[float] = None,
    jobs_per_crew_per_day: Optional[float] = None,
    crew_size: Optional[int] = None,
    shift_hours: Optional[float] = None,
    hourly_wage_usd: Optional[float] = None,
    overtime_multiplier: Optional[float] = None,
    max_extra_crews: Optional[int] = None,
):
    a = assumptions_from(
        share_of_complaints=share_of_complaints,
        revenue_per_job_usd=revenue_per_job_usd,
        jobs_per_crew_per_day=jobs_per_crew_per_day,
        crew_size=crew_size,
        shift_hours=shift_hours,
        hourly_wage_usd=hourly_wage_usd,
        overtime_multiplier=overtime_multiplier,
        max_extra_crews=max_extra_crews,
    )
    try:
        return get_service().forecast(as_of=as_of, assumptions=a)
    except StaleDataError as e:
        raise HTTPException(status_code=409, detail={"message": str(e), "data_last_date": str(e.last_date)})
    except ReplayRangeError as e:
        raise HTTPException(status_code=422, detail={"message": str(e)})


@app.post("/forecast/what-if", response_model=WhatIfResponse)
def forecast_what_if(body: WhatIfRequest):
    return get_service().what_if(body)


@app.get("/history", response_model=List[HistoryDay])
def history(
    days: int = Query(settings.HISTORY_DEFAULT_DAYS, ge=1, le=settings.HISTORY_MAX_DAYS),
    end: Optional[dt.date] = Query(None, description="Last day to include. Empty = newest day in daily.csv."),
):
    return get_service().history(days, end)


@app.get("/events", response_model=List[FloodEvent])
def events():
    return get_service().flood_events()


@app.post("/refresh", response_model=RefreshResponse)
def refresh():
    steps = refresh_data()
    ok = all(s.ok for s in steps) and len(steps) == len(settings.REFRESH_SCRIPTS)
    if ok:
        get_service.cache_clear()
    health = get_service().health()
    return RefreshResponse(ok=ok, steps=steps, data_last_date=health.data_last_date, live_ready=health.live_ready)
