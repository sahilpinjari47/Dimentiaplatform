"""Hyperparameter tuning for the MemCare+ risk-screening models.

Run from the project root:   python scripts/tune_models.py

Method
------
* Same cleaned data and same 80/20 stratified split (random_state=42) as backend/ml.py.
* All tuning is done with 5-fold stratified cross-validation on the 80% TRAINING part only.
  The 20% test part is touched once, at the end, with the already-chosen settings.
* RandomizedSearchCV, scoring = F1. Reported metrics: Accuracy, Precision, Recall, F1-Score.
Results are written to data/tuning_results.json.
"""
import json, os, sys, time
import numpy as np
from scipy.stats import randint, uniform, loguniform
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import RandomizedSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "backend"))
import ml  # noqa: E402

_, df, _ = ml.load_clean()
X, y = df[ml.FEATURES], df["Diagnosis"]
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=.2, random_state=42, stratify=y)
pos, neg = int((ytr == 1).sum()), int((ytr == 0).sum())
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

SPACES = {
    "Random Forest": (RandomForestClassifier(random_state=42, class_weight="balanced", n_jobs=1), {
        "n_estimators": randint(200, 800), "max_depth": randint(4, 20),
        "min_samples_split": randint(2, 20), "min_samples_leaf": randint(1, 10),
        "max_features": ["sqrt", "log2", 0.5, 0.8], "bootstrap": [True, False]}, 25),
    "XGBoost": (XGBClassifier(random_state=42, eval_metric="logloss", scale_pos_weight=neg / pos, n_jobs=1), {
        "n_estimators": randint(100, 600), "max_depth": randint(2, 8),
        "learning_rate": loguniform(0.01, 0.3), "subsample": uniform(0.6, 0.4),
        "colsample_bytree": uniform(0.5, 0.5), "min_child_weight": randint(1, 10),
        "gamma": uniform(0, 2), "reg_lambda": loguniform(0.1, 10)}, 25),
    "Gradient Boosting": (GradientBoostingClassifier(random_state=42), {
        "n_estimators": randint(100, 500), "max_depth": randint(2, 6),
        "learning_rate": loguniform(0.01, 0.3), "subsample": uniform(0.6, 0.4),
        "min_samples_leaf": randint(1, 15)}, 20),
    "SVM (RBF)": (Pipeline([("s", StandardScaler()), ("c", SVC(probability=True, class_weight="balanced", random_state=42))]), {
        "c__C": loguniform(0.1, 100), "c__gamma": loguniform(1e-3, 1)}, 20),
    "Decision Tree": (DecisionTreeClassifier(random_state=42, class_weight="balanced"), {
        "max_depth": randint(3, 15), "min_samples_split": randint(2, 30),
        "min_samples_leaf": randint(1, 15), "criterion": ["gini", "entropy"]}, 20),
    "Logistic Regression": (Pipeline([("s", StandardScaler()), ("c", LogisticRegression(max_iter=3000, class_weight="balanced"))]), {
        "c__C": loguniform(0.01, 100)}, 20),
}


def metrics(model):
    pred = (model.predict_proba(Xte)[:, 1] >= .5).astype(int)
    return {"accuracy": round(accuracy_score(yte, pred), 4), "precision": round(precision_score(yte, pred), 4),
            "recall": round(recall_score(yte, pred), 4), "f1": round(f1_score(yte, pred), 4)}


def cv_acc(model):
    from sklearn.model_selection import cross_val_score
    return round(float(cross_val_score(model, Xtr, ytr, cv=cv, scoring="accuracy").mean()), 4)


out = {}
for name, (est, space, n_iter) in SPACES.items():
    t = time.time()
    # baseline = the settings used before tuning (library defaults, or the old fixed RF / XGB settings)
    base = {"Random Forest": RandomForestClassifier(n_estimators=200, max_depth=8, random_state=42, class_weight="balanced"),
            "XGBoost": XGBClassifier(n_estimators=200, max_depth=4, learning_rate=0.1, random_state=42,
                                     eval_metric="logloss", scale_pos_weight=neg / pos)}.get(name)
    if base is None:
        from sklearn.base import clone
        base = clone(est)
    base_cv = cv_acc(base); base.fit(Xtr, ytr); b = metrics(base)
    rs = RandomizedSearchCV(est, space, n_iter=n_iter, scoring="f1", cv=cv, random_state=42, n_jobs=1, refit=True)
    rs.fit(Xtr, ytr)
    best = rs.best_estimator_
    a = metrics(best)
    out[name] = {"before": {**b, "cv_accuracy": base_cv}, "after": {**a, "cv_accuracy": cv_acc(best), "cv_f1": round(rs.best_score_, 4)},
                 "best_params": {k: (v.item() if hasattr(v, "item") else v) for k, v in rs.best_params_.items()},
                 "n_iter": n_iter, "seconds": round(time.time() - t, 1)}
    print(f"{name:20s} before acc {b['accuracy']:.4f} f1 {b['f1']:.4f} | after acc {a['accuracy']:.4f} "
          f"p {a['precision']:.4f} r {a['recall']:.4f} f1 {a['f1']:.4f} | cv-f1 {rs.best_score_:.4f} | {time.time()-t:.0f}s", flush=True)
    print("   ", out[name]["best_params"], flush=True)

with open(os.path.join(ROOT, "data", "tuning_results.json"), "w") as f:
    json.dump(out, f, indent=2)
print("saved data/tuning_results.json")
