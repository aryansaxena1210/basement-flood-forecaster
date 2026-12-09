import datetime as dt
import subprocess
import sys
import time
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from api import settings
from api.business import plan_day
from api.data import DailyData, StaleDataError, load_data, load_flood_events
from api.predictor import load_predictor
from api.schemas import (
    BusinessAssumptions,
    FloodEvent,
    ForecastResponse,
    HealthResponse,
    HistoryDay,
    HorizonDay,
    RefreshStep,
    WhatIfRequest,
    WhatIfResponse,
)
from src.features.build_features import make_features
from src.models.model_interface import horizon_features

try:
    from zoneinfo import ZoneInfo

    CHICAGO = ZoneInfo(settings.TIMEZONE)
except Exception:
    CHICAGO = None

ForecastSource = Callable[[dt.date], Dict[dt.date, float]]


class ReplayRangeError(ValueError):
    pass


def nws_forecast(issue: dt.date) -> Dict[dt.date, float]:
    from src.data.forecast import daily_rain_forecast

    return daily_rain_forecast(
        today=issue, days=settings.HORIZON_DAYS + 1, timeout=settings.FORECAST_TIMEOUT_SECONDS
    )


def chicago_now() -> dt.datetime:
    if CHICAGO is None:
        return dt.datetime.now().astimezone()
    return dt.datetime.now(CHICAGO)


def risk_level(predicted_calls: float) -> str:
    if predicted_calls >= settings.HIGH_RISK_CALLS:
        return "high"
    if predicted_calls >= settings.MEDIUM_RISK_CALLS:
        return "medium"
    return "low"


class ForecastService:
    def __init__(
        self,
        data: DailyData,
        predictor,
        events: Optional[List[dict]] = None,
        forecast_source: ForecastSource = nws_forecast,
        clock: Callable[[], dt.datetime] = chicago_now,
    ):
        self.data = data
        self.predictor = predictor
        self.events = events or []
        self.forecast_source = forecast_source
        self.clock = clock
        self._history = None

    def today(self) -> dt.date:
        return self.clock().date()

    def _day(self, target, horizon, rain, predicted, actual, a: BusinessAssumptions) -> dict:
        predicted = round(max(0.0, float(predicted)), 1)
        baseline = round(self.data.baseline(target), 1)
        return dict(
            date=target,
            horizon=horizon,
            prcp_in=None if rain is None else round(float(rain), 3),
            predicted_calls=predicted,
            baseline_calls=baseline,
            extra_calls=round(max(0.0, predicted - baseline), 1),
            risk_level=risk_level(predicted),
            actual_calls=actual,
            business=plan_day(predicted, baseline, a),
        )

    #endpoints
    def forecast(self, as_of: Optional[dt.date] = None, assumptions: Optional[BusinessAssumptions] = None):
        a = assumptions or BusinessAssumptions()
        today = self.today()
        if as_of is None or as_of == today:
            mode, issue = "live", today
            frame, assumed_dry, data_through = self.data.live_frame(issue)
            try:
                rain = {d: float(v) for d, v in (self.forecast_source(issue) or {}).items() if v is not None}
                rain_source = "nws" if rain else "none"
            except Exception:
                rain, rain_source = {}, "nws_failed"
        else:
            lo = self.data.first_date + dt.timedelta(days=3)
            hi = min(self.data.last_date + dt.timedelta(days=1), today - dt.timedelta(days=1))
            if not lo <= as_of <= hi:
                raise ReplayRangeError(f"Replay dates must be between {lo} and {hi}.")
            mode, issue = "replay", as_of
            frame, assumed_dry, data_through = self.data.frame, [], as_of - dt.timedelta(days=1)
            rain_source = "recorded"
            rain = {}
            for k in range(settings.HORIZON_DAYS + 1):
                d = issue + dt.timedelta(days=k)
                if self.data.rain_on(d) is not None:
                    rain[d] = self.data.rain_on(d)

        window = [issue + dt.timedelta(days=k) for k in range(settings.HORIZON_DAYS + 1)]
        assumed_dry = sorted(set(assumed_dry) | {d for d in window if d not in rain})

        horizon = []
        for h, (target, feats) in sorted(horizon_features(frame, issue, rain).items()):
            actual = self.data.count_on(target) if mode == "replay" else None
            fields = self._day(target, h, rain.get(target), self.predictor.predict(feats, h), actual, a)
            horizon.append(HorizonDay(**fields))

        return ForecastResponse(
            generated_at=self.clock().replace(microsecond=0),
            mode=mode,
            issue_date=issue,
            model=self.predictor.name,
            model_loaded=self.predictor.is_model,
            data_through=data_through,
            rain_source=rain_source,
            assumed_dry_days=assumed_dry,
            horizon=horizon,
            assumptions=a,
        )

    def what_if(self, req: WhatIfRequest) -> WhatIfResponse:
        a = req.assumptions or BusinessAssumptions()
        day = req.date or self.today() + dt.timedelta(days=1)
        window = pd.date_range(day - dt.timedelta(days=13), day, freq="D")
        rain = pd.Series(0.0, index=window)
        rain.iloc[-8:-1] = req.prior_7d_prcp_in / 7
        rain.iloc[-1] = req.prcp_in
        feats = make_features(pd.DataFrame({"complaint_count": np.nan, "prcp_in": rain})).iloc[-1].to_dict()

        lag_day = day - dt.timedelta(days=2)
        count = self.data.count_on(lag_day)
        if count is None:
            lag_day = self.data.last_date
            count = self.data.count_on(lag_day)
        feats["complaints_lag2"] = count

        fields = self._day(day, 1, req.prcp_in, self.predictor.predict(feats, 1), self.data.count_on(day), a)
        return WhatIfResponse(**fields, complaints_input=count, complaints_input_date=lag_day, assumptions=a)

    def _history_predictions(self) -> pd.Series:
        if self._history is None:
            X = make_features(self.data.frame, complaint_lag=2)
            preds = np.clip(np.asarray(self.predictor.predict_frame(X, 1), dtype=float), 0, None)
            self._history = pd.Series(np.round(preds, 1), index=X.index)
        return self._history

    def history(self, days: int = settings.HISTORY_DEFAULT_DAYS, end: Optional[dt.date] = None) -> List[HistoryDay]:
        frame = self.data.frame if end is None else self.data.frame.loc[: pd.Timestamp(end)]
        frame = frame.iloc[-max(1, days):]
        preds = self._history_predictions()
        return [
            HistoryDay(
                date=ts.date(),
                actual_calls=int(row.complaint_count),
                predicted_calls=float(preds[ts]),
                prcp_in=None if pd.isna(row.prcp_in) else float(row.prcp_in),
                is_spike=int(row.is_spike),
            )
            for ts, row in zip(frame.index, frame.itertuples())
        ]

    def flood_events(self) -> List[FloodEvent]:
        return [FloodEvent(**row) for row in self.events]

    def health(self) -> HealthResponse:
        try:
            self.data.live_frame(self.today())
            live_ready, live_note = True, None
        except StaleDataError as e:
            live_ready, live_note = False, str(e)
        try:
            from src.data.forecast import daily_rain_forecast

            rain_ok = True
        except Exception:
            rain_ok = False
        return HealthResponse(
            status="ok",
            model_loaded=self.predictor.is_model,
            model=self.predictor.name,
            model_note=self.predictor.note,
            data_file=self.data.relative_path(),
            data_is_sample=self.data.is_sample,
            data_first_date=self.data.first_date,
            data_last_date=self.data.last_date,
            last_data_refresh=self.data.loaded_at.replace(microsecond=0),
            live_ready=live_ready,
            live_note=live_note,
            rain_forecast_available=rain_ok,
        )


def refresh_data(runner=subprocess.run) -> List[RefreshStep]:
    for folder in ("311", "noaa"):
        (settings.REPO_ROOT / "data" / "raw" / folder).mkdir(parents=True, exist_ok=True)
    steps = []
    for script in settings.REFRESH_SCRIPTS:
        start = time.time()
        try:
            done = runner(
                [sys.executable, script],
                cwd=settings.REPO_ROOT,
                capture_output=True,
                text=True,
                timeout=settings.REFRESH_TIMEOUT_SECONDS,
            )
            ok = done.returncode == 0
            output = (done.stdout or "") + (done.stderr or "")
        except Exception as e:
            ok, output = False, f"{type(e).__name__}: {e}"
        tail = "\n".join(output.strip().splitlines()[-5:])
        steps.append(RefreshStep(script=script, ok=ok, seconds=round(time.time() - start, 1), output=tail))
        if not ok:
            break
    return steps


def build_service() -> ForecastService:
    data = load_data(now=chicago_now())
    return ForecastService(data, load_predictor(data), events=load_flood_events())
