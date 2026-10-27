"""Data preprocessing + ML model trained on the Alzheimer's dataset.
NOTE: screening indicator only - NOT a medical diagnosis."""
import os, json, hashlib
import numpy as np
import pandas as pd
try:
    if os.environ.get("COGNI_NO_ML"):
        raise ImportError("ML disabled by COGNI_NO_ML")
    from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier, VotingClassifier
    from sklearn.svm import SVC
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import Pipeline
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
    ML_OK = True
except Exception as e:  # app still runs; only the ML risk indicator is disabled
    print("WARNING: scikit-learn unavailable -> ML risk indicator disabled:", e)
    ML_OK = False

try:
    from xgboost import XGBClassifier
    XGB_OK = True
except Exception as e:
    print("WARNING: xgboost unavailable -> XGBoost comparison skipped:", e)
    XGB_OK = False

BASE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(BASE, "..", "data", "alzheimers_disease_data.csv")
# Features that can be estimated from the in-app baseline assessment / caregiver checklist
FEATURES = ["Age", "MMSE", "FunctionalAssessment", "ADL", "MemoryComplaints",
            "BehavioralProblems", "Confusion", "Disorientation",
            "DifficultyCompletingTasks", "Forgetfulness"]

# Hyperparameters found by scripts/tune_models.py (RandomizedSearchCV scored on F1, 5-fold stratified CV on the
# 80% training split only; the 20% test split was never used for tuning). Full log: data/tuning_results.json
TUNED = {
    "rf": dict(n_estimators=539, max_depth=12, min_samples_split=3,
               min_samples_leaf=5, max_features='log2', bootstrap=False),
    "xgb": dict(n_estimators=188, max_depth=3, learning_rate=0.0178601378893971, subsample=0.9233589392465844,
                colsample_bytree=0.5232252063599989, min_child_weight=4, gamma=1.2150897038028767, reg_lambda=8.536189862866832),
    "gb": dict(n_estimators=171, max_depth=2, learning_rate=0.03574712922600244, subsample=0.8394633936788146, min_samples_leaf=11),
    "dt": dict(criterion='gini', max_depth=13, min_samples_leaf=10, min_samples_split=29),
    "svm": dict(C=15.702970884055384, gamma=0.06251373574521749),
    "lr": dict(C=0.053370327626039576),
}
TUNING = os.path.join(BASE, "..", "data", "tuning_results.json")
MODEL_DIR = os.path.join(BASE, "..", "data", "model")
MODEL_FILE = os.path.join(MODEL_DIR, "final_model.joblib")
_state = {}


def load_clean():
    """Steps: drop IDs -> remove duplicates -> fix missing -> clip outliers (IQR)."""
    raw = pd.read_csv(CSV)
    info = {"raw_rows": len(raw), "raw_cols": raw.shape[1], "missing_cells": int(raw.isnull().sum().sum()),
            "duplicates": int(raw.duplicated().sum())}
    df = raw.drop(columns=["PatientID", "DoctorInCharge"], errors="ignore").drop_duplicates()
    df = df.dropna(subset=["Diagnosis"])
    df = df.fillna(df.median(numeric_only=True))
    for c in ["BMI", "CholesterolTotal", "CholesterolLDL", "CholesterolHDL", "CholesterolTriglycerides"]:
        if c in df:
            q1, q3 = df[c].quantile([.25, .75]); i = q3 - q1
            df[c] = df[c].clip(q1 - 1.5 * i, q3 + 1.5 * i)
    info["clean_rows"] = len(df)
    return raw, df, info


def _signature():
    """Fingerprint of everything the trained model depends on. If it changes, the saved model is retrained."""
    h = hashlib.sha256()
    h.update(open(CSV, "rb").read())
    h.update(json.dumps(TUNED, sort_keys=True, default=str).encode())
    h.update(",".join(FEATURES).encode())
    import sklearn
    h.update(sklearn.__version__.encode())
    if XGB_OK:
        import xgboost
        h.update(xgboost.__version__.encode())
    return h.hexdigest()


def _train(df):
    """Train all models once. Returns (live_model, metrics, comparison, importances)."""
    X, y = df[FEATURES], df["Diagnosis"]
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=.2, random_state=42, stratify=y)
    pos, neg = int((ytr == 1).sum()), int((ytr == 0).sum())

    def score(name, model):
        model.fit(Xtr, ytr)
        p = model.predict_proba(Xte)[:, 1]
        pred = (p >= .5).astype(int)
        return model, {"name": name, "accuracy": round(accuracy_score(yte, pred), 4),
                       "precision": round(precision_score(yte, pred), 4), "recall": round(recall_score(yte, pred), 4),
                       "f1": round(f1_score(yte, pred), 4)}

    # All models use the same 80/20 split and the hyperparameters in TUNED (see scripts/tune_models.py).
    rf, rf_m = score("Random Forest", RandomForestClassifier(random_state=42, class_weight="balanced", **TUNED["rf"]))
    gb, gb_m = score("Gradient Boosting", GradientBoostingClassifier(random_state=42, **TUNED["gb"]))
    members = [("rf", rf), ("gb", gb)]
    comparison = [rf_m, gb_m]
    if XGB_OK:
        xgb, xgb_m = score("XGBoost", XGBClassifier(random_state=42, eval_metric="logloss",
                           scale_pos_weight=neg / max(pos, 1), **TUNED["xgb"]))
        members.append(("xgb", xgb)); comparison.append(xgb_m)
    _, dt_m = score("Decision Tree", DecisionTreeClassifier(random_state=42, class_weight="balanced", **TUNED["dt"]))
    _, svm_m = score("SVM (RBF)", Pipeline([("scale", StandardScaler()), ("clf", SVC(
        probability=True, class_weight="balanced", random_state=42, **TUNED["svm"]))]))
    _, lr_m = score("Logistic Regression", Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(
        max_iter=3000, class_weight="balanced", random_state=42, **TUNED["lr"]))]))
    comparison += [dt_m, svm_m, lr_m]

    # Live model: soft-voting ensemble (average of predicted probabilities) of the tuned tree-based models.
    ens, ens_m = score("Soft-Voting Ensemble", VotingClassifier(members, voting="soft"))
    ens_m["name"] = "Soft-Voting Ensemble (RF+GB" + ("+XGB)" if XGB_OK else ")")
    comparison.insert(0, ens_m)

    imp = sorted(zip(FEATURES, rf.feature_importances_.round(4).tolist()), key=lambda t: -t[1])
    metrics = {"accuracy": ens_m["accuracy"], "precision": ens_m["precision"], "recall": ens_m["recall"], "f1": ens_m["f1"],
               "train_rows": len(Xtr), "test_rows": len(Xte),
               "algorithm": ens_m["name"] + " - tuned, used for live predictions"}
    return ens, metrics, comparison, [{"feature": a, "importance": b} for a, b in imp]


def get(force_retrain=False):
    """Load the saved final model. It is trained only the first time (or when data/settings change)."""
    if _state:
        return _state
    raw, df, info = load_clean()
    if not ML_OK:
        _state.update(model=None, raw=raw, df=df, info=info, importances=[], comparison=[],
                      metrics={"accuracy": 0, "precision": 0, "recall": 0, "f1": 0, "train_rows": 0, "test_rows": 0,
                               "algorithm": "unavailable (install scikit-learn)"})
        return _state
    import joblib
    sig, art = _signature(), None
    if not force_retrain and os.path.exists(MODEL_FILE):
        try:
            saved = joblib.load(MODEL_FILE)
            if saved.get("signature") == sig:
                art = saved
                print("ML model loaded from", os.path.normpath(MODEL_FILE))
        except Exception as e:
            print("Saved model could not be read, retraining:", e)
    if art is None:
        print("Training final model (one time only) ...")
        model, metrics, comparison, importances = _train(df)
        art = {"signature": sig, "model": model, "metrics": metrics, "comparison": comparison, "importances": importances}
        try:
            os.makedirs(MODEL_DIR, exist_ok=True)
            joblib.dump(art, MODEL_FILE + ".tmp", compress=3); os.replace(MODEL_FILE + ".tmp", MODEL_FILE)
            print("Final model saved to", os.path.normpath(MODEL_FILE))
        except Exception as e:  # read-only folder: the app still works, it just retrains next start
            print("WARNING: could not save the model:", e)
    tuning = None
    try:
        tuning = json.load(open(TUNING))
    except Exception:
        pass
    _state.update(model=art["model"], raw=raw, df=df, info=info, metrics=art["metrics"],
                  comparison=art["comparison"], tuning=tuning, importances=art["importances"])
    return _state


def predict_risk(age, mmse, functional, adl, flags):
    s = get()
    if s["model"] is None:
        return None
    row = pd.DataFrame([{
        "Age": age, "MMSE": mmse, "FunctionalAssessment": functional, "ADL": adl,
        "MemoryComplaints": flags.get("memory", 0), "BehavioralProblems": 0,
        "Confusion": flags.get("confusion", 0), "Disorientation": flags.get("disorientation", 0),
        "DifficultyCompletingTasks": flags.get("tasks", 0), "Forgetfulness": flags.get("memory", 0)}])[FEATURES]
    return float(s["model"].predict_proba(row)[0, 1])


def dataset_summary():
    s = get(); df, raw = s["df"], s["raw"]
    return {
        "info": s["info"], "metrics": s["metrics"], "importances": s["importances"], "comparison": s["comparison"], "tuning": s.get("tuning"),
        "diagnosis_counts": {"No Alzheimer's": int((df.Diagnosis == 0).sum()), "Alzheimer's": int((df.Diagnosis == 1).sum())},
        "age": {"min": int(df.Age.min()), "max": int(df.Age.max()), "mean": round(float(df.Age.mean()), 1)},
        "mean_by_diagnosis": {c: {"0": round(float(df[df.Diagnosis == 0][c].mean()), 2),
                                  "1": round(float(df[df.Diagnosis == 1][c].mean()), 2)}
                              for c in ["MMSE", "FunctionalAssessment", "ADL"]},
        "columns": list(raw.columns)}


def preview(n=10):
    return get()["raw"].head(n).replace({np.nan: None}).to_dict(orient="records")


# ---------- LASI (All-India) norms ----------
import json
LASI = os.path.join(BASE, "..", "data", "lasi_norms.json")
_lasi_cache = {}


def lasi_norms():
    if not _lasi_cache:
        try:
            _lasi_cache.update(json.load(open(LASI)))
        except Exception:
            return None
    return _lasi_cache or None


def state_list():
    n = lasi_norms()
    return n["state_list"] if n else []


def peer_compare(age, recall_frac, state=None):
    """Compare the 5-word recall result with LASI peers of the same age band.
    Uses the respondent's own state when it has enough LASI respondents (min_n_for_state_norms),
    otherwise falls back to the national sample. 10-word recall is scaled from the app's 5-word test."""
    n = lasi_norms()
    if not n:
        return None
    band = "45-54" if age < 55 else "55-64" if age < 65 else "65-74" if age < 75 else "75+"
    st = n["states"].get(state or "", {})
    if st.get("n", 0) >= n.get("min_n_for_state_norms", 60) and band in st.get("bands", {}):
        b, label = st["bands"][band], f"{state}, age {band} (LASI n={st['n']})"
    else:
        b = n["national"].get(band)
        if not b:
            return None
        label = f"All-India, age {band} (LASI n={n['n_national']})"
    score10 = recall_frac * 10
    p = b["recall10_pct"]
    pos = ("below the 10th percentile" if score10 < p["10"] else "below the 25th percentile" if score10 < p["25"]
           else "around the median (25th-50th percentile)" if score10 < p["50"] else "above the median")
    return {"age_band": band, "peer_group": label, "your_recall10": round(score10, 1),
            "peer_median": p["50"], "peer_p10": p["10"], "position": pos}
