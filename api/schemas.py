import datetime as dt
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, computed_field

from api import settings

RiskLevel = Literal["low", "medium", "high"]


class BusinessAssumptions(BaseModel):
    share_of_complaints: float = Field(
        settings.SHARE_OF_COMPLAINTS, ge=0, le=1, description="Jobs we get per 311 complaint (0.05 = 1 in 20)"
    )
    revenue_per_job_usd: float = Field(settings.REVENUE_PER_JOB_USD, ge=0, le=100_000)
    jobs_per_crew_per_day: float = Field(settings.JOBS_PER_CREW_PER_DAY, gt=0, le=20)
    crew_size: int = Field(settings.CREW_SIZE, ge=1, le=10)
    shift_hours: float = Field(settings.SHIFT_HOURS, gt=0, le=24)
    hourly_wage_usd: float = Field(settings.HOURLY_WAGE_USD, ge=0, le=500)
    overtime_multiplier: float = Field(settings.OVERTIME_MULTIPLIER, ge=1, le=3)
    max_extra_crews: int = Field(settings.MAX_EXTRA_CREWS, ge=0, le=100)

    @computed_field
    @property
    def crew_day_cost_usd(self) -> float:
        return round(self.crew_size * self.shift_hours * self.hourly_wage_usd * self.overtime_multiplier, 2)


class BusinessPlan(BaseModel):
    expected_jobs: float = Field(..., description="Our share of the predicted complaints")
    extra_jobs: float = Field(..., description="Our share of the complaints above a normal day")
    extra_crews: int = Field(..., description="Extra crews worth calling in (each one earns more than it costs)")
    crew_cost_usd: float = Field(..., description="extra_crews x crew_day_cost_usd")
    jobs_covered: float = Field(..., description="Extra jobs those crews can take")
    revenue_if_staffed_usd: float = Field(..., description="jobs_covered x revenue_per_job_usd")
    net_if_staffed_usd: float = Field(..., description="revenue_if_staffed_usd - crew_cost_usd")
    revenue_lost_if_not_staffed_usd: float = Field(..., description="extra_jobs x revenue_per_job_usd")
    jobs_over_capacity: float = Field(..., description="Extra jobs even max_extra_crews can't take")


class HorizonDay(BaseModel):
    date: dt.date
    horizon: int = Field(..., description="1 = tomorrow, 2 = the day after (from the issue date)")
    prcp_in: Optional[float] = Field(None, description="Rain used for this day, inches. null = unknown, counted as 0")
    predicted_calls: float = Field(..., description="Predicted 311 complaints that day")
    baseline_calls: float = Field(..., description="A normal day for this month")
    extra_calls: float = Field(..., description="predicted_calls - baseline_calls, never below 0")
    risk_level: RiskLevel
    actual_calls: Optional[int] = Field(None, description="Real count, when the day is in daily.csv (replay)")
    business: BusinessPlan


class ForecastResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    generated_at: dt.datetime
    mode: Literal["live", "replay"]
    issue_date: dt.date = Field(..., description="The day the forecast is made from ('today')")
    model: str
    model_loaded: bool
    data_through: dt.date = Field(..., description="Newest day of real 311 data used")
    rain_source: Literal["nws", "recorded", "none", "nws_failed"]
    assumed_dry_days: List[dt.date] = Field(..., description="Days whose rain was unknown and counted as 0")
    horizon: List[HorizonDay]
    assumptions: BusinessAssumptions


class WhatIfRequest(BaseModel):
    prcp_in: float = Field(..., ge=0, le=20, description="Rain on the day, inches")
    prior_7d_prcp_in: float = Field(
        0.0, ge=0, le=40, description="Total rain over the 7 days before, inches. Spread evenly over them."
    )
    date: Optional[dt.date] = Field(None, description="Day to predict. Default: tomorrow (Chicago).")
    assumptions: Optional[BusinessAssumptions] = None


class WhatIfResponse(HorizonDay):
    complaints_input: int = Field(..., description="Recent complaint count given to the model")
    complaints_input_date: dt.date = Field(..., description="The day that count is from")
    assumptions: BusinessAssumptions


class HistoryDay(BaseModel):
    date: dt.date
    actual_calls: int
    predicted_calls: Optional[float] = Field(..., description="Model's tomorrow-forecast for that day (in-sample)")
    prcp_in: Optional[float]
    is_spike: int = Field(..., description="1 inside a flood event. For shading charts only.")


class FloodEvent(BaseModel):
    event_id: int
    start_date: dt.date
    end_date: dt.date
    peak_date: dt.date
    peak_count: int
    total_complaints: int
    big: bool
    confirmed: Optional[Literal["yes", "unsure", "no"]] = None
    notes: Optional[str] = None


class HealthResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    status: Literal["ok"]
    model_loaded: bool = Field(..., description="false means the placeholder is answering")
    model: str
    model_note: Optional[str] = Field(None, description="Why the real model isn't loaded, if it isn't")
    data_file: str
    data_is_sample: bool = Field(..., description="true means the numbers come from the fake sample")
    data_first_date: dt.date
    data_last_date: dt.date
    last_data_refresh: dt.datetime = Field(..., description="When the API loaded the data")
    live_ready: bool = Field(..., description="Can GET /forecast run live right now, without a refresh?")
    live_note: Optional[str] = None
    rain_forecast_available: bool


class RefreshStep(BaseModel):
    script: str
    ok: bool
    seconds: float
    output: str = Field(..., description="Last lines the script printed")


class RefreshResponse(BaseModel):
    ok: bool
    steps: List[RefreshStep]
    data_last_date: dt.date
    live_ready: bool
