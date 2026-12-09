import statistics

import numpy as np

from api import settings
from api.data import DailyData

RAIN_3D_BINS = (0.0, 0.25, 0.5, 1.0, 2.0, 3.0)


def rain_bin(rain_3d: float) -> int:
    i = 0
    for k, lower in enumerate(RAIN_3D_BINS):
        if rain_3d >= lower:
            i = k
    return i


class ModelPredictor:
    is_model = True
    note = None

    def __init__(self, model):
        self.model = model
        self.name = model.name

    def predict(self, features: dict, horizon: int = 1) -> float:
        return float(self.model.predict(features, horizon))

    def predict_frame(self, X, horizon: int = 1):
        return self.model.predict_frame(X, horizon)


class StubPredictor:

    name = "placeholder: normal day + typical jump for this much 3-day rain"
    is_model = False

    def __init__(self, data: DailyData, note: str = None):
        self.note = note
        self.baseline_by_month = data.baseline_by_month
        rain3 = data.frame["prcp_in"].fillna(0.0).rolling(3, min_periods=1).sum()
        by_bin = {i: [] for i in range(len(RAIN_3D_BINS))}
        for r3, count in zip(rain3, data.frame["complaint_count"]):
            by_bin[rain_bin(r3)].append(count)
        medians, last = [], 0.0
        for i in range(len(RAIN_3D_BINS)):
            m = float(statistics.median(by_bin[i])) if by_bin[i] else last
            last = max(m, last)
            medians.append(last)
        self.uplift = [round(m - medians[0], 1) for m in medians]

    def predict(self, features: dict, horizon: int = 1) -> float:
        return self.baseline_by_month[int(features["month"])] + self.uplift[rain_bin(features["rain_3d"])]

    def predict_frame(self, X, horizon: int = 1):
        return np.array([self.predict(row, horizon) for row in X.to_dict("records")])


def load_predictor(data: DailyData):
    try:
        from src.models.model_interface import load_best_model

        return ModelPredictor(load_best_model(settings.MODEL_DIR))
    except Exception as e:
        return StubPredictor(data, note=f"Best model not loaded ({type(e).__name__}: {e}). Using the placeholder.")
