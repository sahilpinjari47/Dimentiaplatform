"""Build leakage-resistant sequences from real SQLite game sessions.

The target is next-session accuracy >= TARGET_ACCURACY (an operational game-performance
label, not a clinical outcome). Users are kept intact across train/validation/test splits.
"""
from __future__ import annotations
import math
import sqlite3
from collections import Counter
import numpy as np
import pandas as pd

GAMES = ["matching", "sequence", "recall", "object", "pattern", "word", "stroop", "nback", "trail", "hanoi", "digitback"]
DIFFICULTIES = ["easy", "medium", "hard"]
NUMERIC = ["accuracy", "avg_rt_ms", "correct", "wrong", "attempts", "completed", "duration_s"]
FEATURE_COLUMNS = NUMERIC + [f"game_{g}" for g in GAMES] + [f"difficulty_{d}" for d in DIFFICULTIES]
DEFAULT_WINDOW = 5
TARGET_ACCURACY = 0.70
MIN_USERS = 20
MIN_SEQUENCES = 100
MIN_SESSIONS_PER_USER = DEFAULT_WINDOW + 1


def read_sessions(db_path: str) -> pd.DataFrame:
    """Read session data from SQLite or an Admin-exported pseudonymized CSV."""
    if str(db_path).lower().endswith(".csv"):
        df = pd.read_csv(db_path)
        required = ["id", "user_id", "game", "difficulty", "correct", "wrong", "accuracy",
                    "avg_rt_ms", "attempts", "completed", "duration_s", "ts"]
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError("Session CSV is missing required columns: " + ", ".join(missing))
        return df[required].dropna(subset=["user_id"]).sort_values(["user_id", "ts", "id"], kind="stable")
    con = sqlite3.connect(db_path)
    try:
        df = pd.read_sql_query(
            "SELECT id,user_id,game,difficulty,correct,wrong,accuracy,avg_rt_ms,attempts,completed,duration_s,ts "
            "FROM sessions WHERE user_id IS NOT NULL ORDER BY user_id, ts, id", con)
    finally:
        con.close()
    return df


def _numeric_row(row: dict) -> dict:
    out = {}
    for col in NUMERIC:
        try: val = float(row.get(col) or 0)
        except (TypeError, ValueError): val = 0.0
        if not math.isfinite(val): val = 0.0
        out[col] = val
    # response time is highly skewed; log transform, with a safe floor
    out["avg_rt_ms"] = math.log1p(max(0.0, out["avg_rt_ms"]))
    for g in GAMES: out[f"game_{g}"] = float(str(row.get("game", "")) == g)
    for d in DIFFICULTIES: out[f"difficulty_{d}"] = float(str(row.get("difficulty", "")) == d)
    return out


def build_sequences(sessions: pd.DataFrame, window: int = DEFAULT_WINDOW,
                    target_accuracy: float = TARGET_ACCURACY):
    """Return X (n, window, features), y, groups and metadata from real sessions only."""
    required = {"id", "user_id", "game", "difficulty", "accuracy", "ts"}
    if not required.issubset(sessions.columns):
        raise ValueError("Session table is missing required columns: " + ", ".join(sorted(required - set(sessions.columns))))
    X, y, groups, meta = [], [], [], []
    df = sessions.copy()
    df["ts_sort"] = pd.to_datetime(df["ts"], errors="coerce")
    df = df.sort_values(["user_id", "ts_sort", "id"], kind="stable")
    for uid, part in df.groupby("user_id", sort=False):
        rows = part.to_dict("records")
        encoded = [_numeric_row(r) for r in rows]
        for target_idx in range(window, len(rows)):
            X.append([[encoded[j][c] for c in FEATURE_COLUMNS]
                      for j in range(target_idx - window, target_idx)])
            try: acc = float(rows[target_idx].get("accuracy") or 0)
            except (TypeError, ValueError): acc = 0.0
            y.append(int(acc >= target_accuracy))
            groups.append(str(uid))
            meta.append({"user_id": str(uid), "target_session_id": int(rows[target_idx]["id"]),
                         "target_ts": str(rows[target_idx].get("ts", "")), "target_accuracy": acc})
    if not X:
        return np.empty((0, window, len(FEATURE_COLUMNS)), dtype=np.float32), np.array([], dtype=np.int64), np.array([], dtype=str), meta
    return np.asarray(X, dtype=np.float32), np.asarray(y, dtype=np.int64), np.asarray(groups), meta


def data_readiness(sessions: pd.DataFrame, X=None, y=None, groups=None) -> dict:
    per_user = sessions.groupby("user_id").size() if len(sessions) and "user_id" in sessions else pd.Series(dtype=int)
    eligible_users = int((per_user >= MIN_SESSIONS_PER_USER).sum())
    seq_count = int(len(X)) if X is not None else int(sum(max(0, int(n) - DEFAULT_WINDOW) for n in per_user))
    class_counts = Counter(map(int, y)) if y is not None else Counter()
    ready = eligible_users >= MIN_USERS and seq_count >= MIN_SEQUENCES and len(class_counts) == 2 and min(class_counts.values()) >= 20
    reasons = []
    if eligible_users < MIN_USERS: reasons.append(f"Need at least {MIN_USERS} users with {MIN_SESSIONS_PER_USER}+ sessions each; currently {eligible_users}.")
    if seq_count < MIN_SEQUENCES: reasons.append(f"Need at least {MIN_SEQUENCES} eligible sequences; currently {seq_count}.")
    if y is not None and (len(class_counts) < 2 or min(class_counts.values(), default=0) < 20):
        reasons.append("Need at least 20 target examples in each class (next-session accuracy below 70% vs at least 70%).")
    return {"ready": bool(ready), "session_count": int(len(sessions)), "user_count": int(sessions["user_id"].nunique()) if len(sessions) else 0,
            "eligible_users": eligible_users, "sequence_count": seq_count,
            "target_class_counts": {str(k): int(v) for k, v in class_counts.items()},
            "window_sessions": DEFAULT_WINDOW, "target_accuracy_threshold": TARGET_ACCURACY,
            "minimum_users": MIN_USERS, "minimum_sequences": MIN_SEQUENCES, "reasons": reasons}


def latest_window(sessions: pd.DataFrame, window: int = DEFAULT_WINDOW):
    """Encode the latest `window` observed sessions for next-session inference."""
    if len(sessions) < window:
        raise ValueError(f"Need at least {window} saved sessions for this user.")
    part = sessions.copy()
    part["ts_sort"] = pd.to_datetime(part["ts"], errors="coerce")
    part = part.sort_values(["ts_sort", "id"], kind="stable").tail(window)
    rows = [_numeric_row(r) for r in part.to_dict("records")]
    return np.asarray([[[row[c] for c in FEATURE_COLUMNS] for row in rows]], dtype=np.float32)
