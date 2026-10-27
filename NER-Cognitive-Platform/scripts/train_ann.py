"""Train and evaluate a separate ANN/MLP model for the Alzheimer's dataset.

Run from the project root:
    python scripts/train_ann.py

This does not replace backend/ml.py's existing soft-voting ensemble.
Metrics are calculated on a held-out stratified test split. No ROC-AUC is used.
"""
from __future__ import annotations

import json
import os
import sys
import warnings
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(ROOT, "data", "alzheimers_disease_data.csv")
MODEL_DIR = os.path.join(ROOT, "data", "model")
MODEL_PATH = os.path.join(MODEL_DIR, "ann_model.joblib")
METRICS_PATH = os.path.join(MODEL_DIR, "ann_metrics.json")
FEATURES = [
    "Age", "MMSE", "FunctionalAssessment", "ADL", "MemoryComplaints",
    "BehavioralProblems", "Confusion", "Disorientation",
    "DifficultyCompletingTasks", "Forgetfulness",
]
RANDOM_STATE = 42


def main() -> int:
    if not os.path.isfile(CSV_PATH):
        print(f"ERROR: Dataset not found: {CSV_PATH}")
        return 1

    raw = pd.read_csv(CSV_PATH)
    missing = [c for c in FEATURES + ["Diagnosis"] if c not in raw.columns]
    if missing:
        print("ERROR: Required dataset columns are missing:", ", ".join(missing))
        return 1

    # Match the existing app's ten-feature model contract. IDs are never used as features.
    df = raw[FEATURES + ["Diagnosis"]].copy()
    df["Diagnosis"] = pd.to_numeric(df["Diagnosis"], errors="coerce")
    df = df.dropna(subset=["Diagnosis"])
    df = df[df["Diagnosis"].isin([0, 1])]
    for col in FEATURES:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.replace([np.inf, -np.inf], np.nan).drop_duplicates()
    if len(df) < 30 or df["Diagnosis"].nunique() != 2:
        print("ERROR: Need at least 30 usable rows and both diagnosis classes to train/evaluate ANN.")
        return 1

    X, y = df[FEATURES], df["Diagnosis"].astype(int)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=RANDOM_STATE, stratify=y
    )

    # Imputation and scaling are fitted inside the training pipeline to avoid leakage.
    model = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
        ("ann", MLPClassifier(
            hidden_layer_sizes=(64, 32), activation="relu", solver="adam",
            alpha=0.001, batch_size=32, learning_rate_init=0.001,
            max_iter=700, early_stopping=True, validation_fraction=0.15,
            n_iter_no_change=25, random_state=RANDOM_STATE,
        )),
    ])

    warnings.filterwarnings("ignore", category=ConvergenceWarning)
    print(f"Training ANN on {len(X_train)} rows; holding out {len(X_test)} rows for final testing...")
    model.fit(X_train, y_train)
    pred = model.predict(X_test).astype(int)
    cm = confusion_matrix(y_test, pred, labels=[0, 1])
    ann = model.named_steps["ann"]
    metrics = {
        "status": "trained",
        "model_name": "ANN / MLP (64, 32)",
        "algorithm": "Multilayer Perceptron (ReLU hidden layers; Adam optimizer)",
        "dataset": os.path.relpath(CSV_PATH, ROOT).replace("\\", "/"),
        "features": FEATURES,
        "target": "Diagnosis",
        "random_state": RANDOM_STATE,
        "test_size": 0.20,
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "accuracy": round(float(accuracy_score(y_test, pred)), 4),
        "precision": round(float(precision_score(y_test, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, pred, zero_division=0)), 4),
        "confusion_matrix": cm.tolist(),
        "confusion_matrix_labels": ["No Alzheimer's (0)", "Alzheimer's (1)"],
        "classification_report": classification_report(
            y_test, pred, labels=[0, 1], target_names=["No Alzheimer's", "Alzheimer's"],
            output_dict=True, zero_division=0,
        ),
        "epochs_run": int(getattr(ann, "n_iter_", 0)),
        "best_validation_score": round(float(getattr(ann, "best_validation_score_", 0.0)), 4),
        "trained_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "disclaimer": "Research/educational dataset classification only; not a medical diagnosis.",
    }

    os.makedirs(MODEL_DIR, exist_ok=True)
    # Write temporary files first to avoid leaving a partially written artifact.
    model_tmp, metrics_tmp = MODEL_PATH + ".tmp", METRICS_PATH + ".tmp"
    joblib.dump({"model": model, "features": FEATURES, "model_name": metrics["model_name"]}, model_tmp, compress=3)
    with open(metrics_tmp, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    os.replace(model_tmp, MODEL_PATH)
    os.replace(metrics_tmp, METRICS_PATH)

    print("\nANN evaluation on held-out test split")
    print(f"Accuracy : {metrics['accuracy']:.4f}")
    print(f"Precision: {metrics['precision']:.4f}")
    print(f"Recall   : {metrics['recall']:.4f}")
    print(f"F1-score : {metrics['f1']:.4f}")
    print("Confusion matrix (rows=true class 0/1, columns=predicted class 0/1):")
    print(cm)
    print(f"\nSaved model:   {MODEL_PATH}")
    print(f"Saved metrics: {METRICS_PATH}")
    print("Existing ML ensemble has not been changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
