"""Train LSTM and GRU on real cognitive-game sessions only.

Run from project root: python scripts/train_sequence_model.py
Requires TensorFlow. Will refuse to train unless real-session data meets readiness gates.
Train/validation/test are split by user ID, so one user's sessions cannot leak across splits.
Target: whether the next session's game accuracy is >= 70%; this is not a clinical target.
"""
from __future__ import annotations
import argparse, json, os, sys, random
from datetime import datetime, timezone
import numpy as np
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix, classification_report
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
from sequence_data import read_sessions, build_sequences, data_readiness, FEATURE_COLUMNS, DEFAULT_WINDOW
DB_PATH = os.path.abspath(os.environ.get("DATABASE_PATH", os.path.join(ROOT, "backend", "app.db")))
MODEL_DIR = os.path.join(ROOT, "data", "model")
METRICS_PATH = os.path.join(MODEL_DIR, "sequence_metrics.json")
RANDOM_STATE = 42


def group_split(groups, test_size, seed):
    splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    idx_a, idx_b = next(splitter.split(np.zeros(len(groups)), groups=groups))
    return idx_a, idx_b


def main():
    parser = argparse.ArgumentParser(description="Train the LSTM/GRU game-performance model on real sessions.")
    parser.add_argument("--input", help="Optional Admin-exported pseudonymized gameplay CSV. If omitted, DATABASE_PATH/SQLite is used.")
    args = parser.parse_args()
    data_path = os.path.abspath(args.input) if args.input else DB_PATH
    os.makedirs(MODEL_DIR, exist_ok=True)
    if not os.path.isfile(data_path):
        print(f"Not enough real data: data source not found at {data_path}. Play games or download the Admin research CSV; no model was trained.")
        return 2
    try:
        sessions = read_sessions(data_path)
    except Exception as exc:
        print(f"Could not read session data: {exc}")
        return 2
    X, y, groups, meta = build_sequences(sessions)
    readiness = data_readiness(sessions, X, y, groups)
    if not readiness["ready"]:
        readiness.update({"status": "not_enough_data", "model_name": "LSTM / GRU sequence model",
                          "message": "Training skipped. Collect more real gameplay sessions; no synthetic data was generated.",
                          "checked_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        with open(METRICS_PATH, "w", encoding="utf-8") as f: json.dump(readiness, f, indent=2)
        print("TRAINING SKIPPED — not enough eligible real session data.")
        for reason in readiness["reasons"]: print(" -", reason)
        print("Status saved to", METRICS_PATH)
        return 2
    try:
        import tensorflow as tf
    except ImportError:
        print("TensorFlow is not installed. Install a Python/TensorFlow-compatible version with: python -m pip install tensorflow")
        return 3
    random.seed(RANDOM_STATE); np.random.seed(RANDOM_STATE); tf.random.set_seed(RANDOM_STATE)

    # First reserve a completely held-out group of users for final testing.
    trainval_idx, test_idx = group_split(groups, 0.20, RANDOM_STATE)
    train_rel, val_rel = group_split(groups[trainval_idx], 0.20, RANDOM_STATE + 1)
    train_idx, val_idx = trainval_idx[train_rel], trainval_idx[val_rel]
    for name, ix in (("train", train_idx), ("validation", val_idx), ("test", test_idx)):
        if len(np.unique(y[ix])) < 2:
            print(f"Split {name} does not contain both classes. Collect more diverse real sessions; no model trained.")
            return 2
    results = {}
    for model_type in ("LSTM", "GRU"):
        tf.keras.backend.clear_session()
        RNN = tf.keras.layers.LSTM if model_type == "LSTM" else tf.keras.layers.GRU
        model = tf.keras.Sequential([
            tf.keras.layers.Input(shape=(DEFAULT_WINDOW, len(FEATURE_COLUMNS))),
            RNN(32, dropout=0.15, recurrent_dropout=0.0),
            tf.keras.layers.Dense(16, activation="relu"),
            tf.keras.layers.Dropout(0.15),
            tf.keras.layers.Dense(1, activation="sigmoid")])
        model.compile(optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
                      loss="binary_crossentropy", metrics=[tf.keras.metrics.BinaryAccuracy(name="accuracy")])
        cb = [tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=10, restore_best_weights=True)]
        model.fit(X[train_idx], y[train_idx], validation_data=(X[val_idx], y[val_idx]),
                  epochs=100, batch_size=32, verbose=0, callbacks=cb, class_weight={
                      0: len(y[train_idx]) / (2 * max(1, int((y[train_idx] == 0).sum()))),
                      1: len(y[train_idx]) / (2 * max(1, int((y[train_idx] == 1).sum())))})
        val_prob = model.predict(X[val_idx], verbose=0).ravel()
        val_pred = (val_prob >= 0.5).astype(int)
        test_pred = (model.predict(X[test_idx], verbose=0).ravel() >= 0.5).astype(int)
        cm = confusion_matrix(y[test_idx], test_pred, labels=[0, 1])
        results[model_type] = {"model": model, "val_f1": float(f1_score(y[val_idx], val_pred, zero_division=0)),
            "metrics": {"accuracy": float(accuracy_score(y[test_idx], test_pred)),
                        "precision": float(precision_score(y[test_idx], test_pred, zero_division=0)),
                        "recall": float(recall_score(y[test_idx], test_pred, zero_division=0)),
                        "f1": float(f1_score(y[test_idx], test_pred, zero_division=0)),
                        "confusion_matrix": cm.tolist(),
                        "classification_report": classification_report(y[test_idx], test_pred, labels=[0,1],
                            target_names=["next-session accuracy <70%", "next-session accuracy >=70%"],
                            output_dict=True, zero_division=0)},
            "epochs_run": len(model.history.history["loss"])}
    # Choose architecture using validation F1 only. The test set is not used for model selection.
    best_type = max(results, key=lambda k: results[k]["val_f1"])
    best_path = os.path.join(MODEL_DIR, "sequence_model.keras")
    temp_path = os.path.join(MODEL_DIR, "sequence_model.tmp.keras")
    results[best_type]["model"].save(temp_path)
    os.replace(temp_path, best_path)
    report = {"status": "trained", "model_name": best_type, "architecture_comparison": {
        k: {"validation_f1": round(v["val_f1"], 4), "test_metrics": {m: (round(x,4) if isinstance(x,float) else x) for m,x in v["metrics"].items() if m != "classification_report"}, "epochs_run": v["epochs_run"]}
        for k,v in results.items()}, "selected_model": best_type,
        "metrics": {k: (round(v,4) if isinstance(v,float) else v) for k,v in results[best_type]["metrics"].items()},
        "dataset": readiness, "input_features": FEATURE_COLUMNS, "window_sessions": DEFAULT_WINDOW,
        "target": "next-session accuracy >= 0.70", "target_is_clinical": False,
        "split_strategy": "group split by user_id: 64% train, 16% validation, 20% held-out test (approximate)",
        "trained_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "disclaimer": "Game-performance research only. Not a dementia diagnosis or measure of disease progression."}
    with open(METRICS_PATH, "w", encoding="utf-8") as f: json.dump(report, f, indent=2)
    print(f"Selected model: {best_type}; test metrics (held-out users):")
    print(json.dumps(report["metrics"], indent=2))
    print("Data source:", data_path)
    print("Saved model:", best_path); print("Saved metrics:", METRICS_PATH)
    return 0

if __name__ == "__main__": raise SystemExit(main())
