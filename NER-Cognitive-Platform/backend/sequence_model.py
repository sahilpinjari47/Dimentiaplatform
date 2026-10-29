"""Status and inference helpers for optional LSTM/GRU game-session model."""
import json, os, threading
import numpy as np
from sequence_data import read_sessions, build_sequences, latest_window, data_readiness, FEATURE_COLUMNS, DEFAULT_WINDOW
BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
DB_PATH = os.path.abspath(os.environ.get("DATABASE_PATH", os.path.join(BASE, "app.db")))
MODEL_PATH = os.path.join(ROOT, "data", "model", "sequence_model.keras")
METRICS_PATH = os.path.join(ROOT, "data", "model", "sequence_metrics.json")
_lock = threading.Lock()
_cache = {"mtime": None, "model": None}

def summary():
    try:
        sessions = read_sessions(DB_PATH) if os.path.isfile(DB_PATH) else __import__("pandas").DataFrame(columns=["user_id"])
        X, y, groups, _ = build_sequences(sessions) if len(sessions) else (None, None, None, [])
        readiness = data_readiness(sessions, X, y, groups)
    except Exception as exc:
        return {"status":"error", "message":f"Could not inspect game sessions: {exc}", "metrics":None}
    stored = {}
    if os.path.isfile(METRICS_PATH):
        try:
            with open(METRICS_PATH, encoding="utf-8") as f: stored = json.load(f)
        except (OSError, ValueError): stored = {}
    if stored.get("status") == "trained" and readiness.get("ready") and os.path.isfile(MODEL_PATH):
        return {"status":"trained", "message":"Metrics from a held-out test set of users.", "readiness":readiness, "metrics":stored}
    return {"status":"not_enough_data", "model_name":"LSTM / GRU", "message":"Model is only enabled after sufficient real game-session data is available.",
            "readiness":readiness, "metrics":None}

def predict_user(uid):
    status = summary()
    if status.get("status") != "trained":
        raise FileNotFoundError("LSTM/GRU is not trained on enough real session data yet.")
    try: import tensorflow as tf
    except ImportError: raise RuntimeError("TensorFlow is required for sequence-model inference.")
    sessions = read_sessions(DB_PATH)
    user_sessions = sessions[sessions.user_id.astype(str) == str(uid)]
    if len(user_sessions) < DEFAULT_WINDOW: raise ValueError(f"User {uid} needs at least {DEFAULT_WINDOW} saved sessions.")
    X = latest_window(user_sessions)
    mtime = os.path.getmtime(MODEL_PATH)
    with _lock:
        if _cache["model"] is None or _cache["mtime"] != mtime:
            _cache["model"] = tf.keras.models.load_model(MODEL_PATH); _cache["mtime"] = mtime
        model = _cache["model"]
    p = float(model.predict(X[-1:], verbose=0).ravel()[0])
    return {"model":status["metrics"].get("selected_model", "LSTM/GRU"), "predicted_next_session_class":int(p >= .5),
            "probability_accuracy_at_least_70_percent":round(p,4),
            "interpretation":"Game-performance estimate only; not a clinical assessment."}
