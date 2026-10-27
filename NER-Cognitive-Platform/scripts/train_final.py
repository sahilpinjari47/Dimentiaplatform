"""Train the final MemCare+ model once and save it to data/model/final_model.joblib.

Run from the project root:   python scripts/train_final.py
The app loads this file at start-up, so it does not train again on every run.
Run this script again only if you change the data or the hyperparameters in backend/ml.py (TUNED).
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
import ml

t = time.time()
s = ml.get(force_retrain=True)
m = s["metrics"]
print(f"Done in {time.time() - t:.1f}s -> {os.path.normpath(ml.MODEL_FILE)}")
print(f"Test split: accuracy {m['accuracy']:.4f}, precision {m['precision']:.4f}, recall {m['recall']:.4f}, F1 {m['f1']:.4f}")
