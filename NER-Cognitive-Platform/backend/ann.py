"""Read-only inference/metrics helpers for the optional ANN model."""
import json
import os
import threading

import joblib
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE, "..", "data", "model")
MODEL_PATH = os.path.join(MODEL_DIR, "ann_model.joblib")
METRICS_PATH = os.path.join(MODEL_DIR, "ann_metrics.json")
FEATURES = [
    "Age", "MMSE", "FunctionalAssessment", "ADL", "MemoryComplaints",
    "BehavioralProblems", "Confusion", "Disorientation",
    "DifficultyCompletingTasks", "Forgetfulness",
]
_lock = threading.Lock()
_cache = {"mtime": None, "artifact": None}


def summary():
    """Return training status and stored test metrics without triggering training."""
    if not (os.path.isfile(MODEL_PATH) and os.path.isfile(METRICS_PATH)):
        return {
            "status": "not_trained",
            "model_name": "ANN / MLP (64, 32)",
            "message": "ANN model has not been trained yet. Run: python scripts/train_ann.py",
            "metrics": None,
        }
    try:
        with open(METRICS_PATH, encoding="utf-8") as f:
            metrics = json.load(f)
        return {"status": "trained", "model_name": metrics.get("model_name", "ANN / MLP"),
                "message": "Metrics from the held-out test split.", "metrics": metrics}
    except (OSError, ValueError) as exc:
        return {"status": "error", "model_name": "ANN / MLP", "message": f"Could not read ANN metrics: {exc}", "metrics": None}


def _load_artifact():
    if not os.path.isfile(MODEL_PATH):
        raise FileNotFoundError("ANN model is not trained yet. Run: python scripts/train_ann.py")
    mtime = os.path.getmtime(MODEL_PATH)
    with _lock:
        if _cache["artifact"] is None or _cache["mtime"] != mtime:
            _cache["artifact"] = joblib.load(MODEL_PATH)
            _cache["mtime"] = mtime
        return _cache["artifact"]


def predict(payload):
    artifact = _load_artifact()
    features = artifact.get("features", FEATURES)
    missing = [f for f in features if f not in payload]
    if missing:
        raise ValueError("Missing required features: " + ", ".join(missing))
    values = {}
    for feature in features:
        try:
            value = float(payload[feature])
        except (TypeError, ValueError):
            raise ValueError(f"Feature '{feature}' must be numeric")
        if not np.isfinite(value):
            raise ValueError(f"Feature '{feature}' must be finite")
        values[feature] = value
    X = pd.DataFrame([values], columns=features)
    model = artifact["model"]
    pred = int(model.predict(X)[0])
    probability = None
    if hasattr(model, "predict_proba"):
        probability = float(model.predict_proba(X)[0][list(model.classes_).index(1)])
    return {
        "model": artifact.get("model_name", "ANN / MLP"),
        "prediction": pred,
        "predicted_class": "Alzheimer's" if pred == 1 else "No Alzheimer's",
        "class_1_probability": round(probability, 4) if probability is not None else None,
        "disclaimer": "Research/educational dataset classification only; not a medical diagnosis.",
    }
