# MemCare+ (NER Cognitive Platform)
**AI-Based Cognitive Gaming & Memory Assistance Platform for Elderly Dementia Patients — All-India, with a North-East focus**

A local web application with a professional dashboard UI: 11 cognitive games, a baseline assessment compared against
India-wide cognition norms, adaptive difficulty, memory-assistance tools, a caregiver reports dashboard, and a
tuned soft-voting ensemble (Random Forest + Gradient Boosting + XGBoost) trained on the Alzheimer's dataset.

> Research prototype. The ML output is a *screening indicator*, **not a medical diagnosis**.

## 1. Quick start (Windows)
1. Install **Python 3.9+** from https://www.python.org/downloads/ - tick **"Add python.exe to PATH"**.
2. Extract the zip, open the folder, **double-click `run.bat`**.
3. Wait 20-60 s (first run installs libraries and trains the model). The browser opens at **http://localhost:5000**.
4. Keep the black window open while using the app. Press `Ctrl+C` to stop.

**Mac / Linux:** `./run.sh`

**Manual (Command Prompt), one command per line:**
```
cd /d C:\path\to\NER-Cognitive-Platform
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python backend\app.py
```
Do **not** double-click `frontend\index.html` - it only works through the server.

## 2. Project structure
```
NER-Cognitive-Platform/
|-- run.bat / run.sh            one-click launchers (auto-detect Python, install, start)
|-- requirements.txt
|-- data/
|   |-- alzheimers_disease_data.csv  Kaggle Alzheimer's data: 2,149 patients x 35 columns (trains the ML model)
|   |-- lasi_cognition.csv           LASI respondent-level cognition + health, all 36 states/UTs, age 45+
|   `-- lasi_norms.json              LASI age-band cognition norms: national + per-state
|-- docs/LASI_Codebook.pdf      Harmonized LASI A.3 documentation
|-- scripts/build_lasi_norms.py rebuilds the two LASI files from H_LASI_a3.sav
|-- scripts/train_final.py      trains the existing ML ensemble -> data/model/final_model.joblib
|-- scripts/train_ann.py        trains/evaluates the separate ANN/MLP -> data/model/ann_model.joblib + ann_metrics.json
|-- scripts/tune_models.py      hyperparameter search (5-fold CV, training split only) -> data/tuning_results.json
|-- backend/
|   |-- app.py                  Flask REST API, SQLite, logging, health check, ANN endpoints
|   |-- ml.py                   existing tuned models + soft-voting ensemble + LASI peer comparison
|   `-- ann.py                  separate ANN model loading, metrics and inference
|-- frontend/                   index.html, style.css, app.js - sidebar dashboard UI, no build step, works offline
|-- tests/test_api.py           python -m unittest discover tests -v
`-- logs/app.log                created on first run (errors are written here)
```

## 3. What's in the app
**Sidebar navigation:** Home · Assessment · Cognitive Games · Memory Assistant · Progress · Reports · Resources · About · Data & Model

- **Home** - dashboard-style overview: hero banner, 4 quick-start feature cards, a cognitive-health donut with
  Memory/Attention/Problem-Solving/Reaction subscores, recent activity feed, a daily tip, quick actions and an
  emergency-contact card with a Call button.
- **Assessment** - word recall, digit span, reaction time and pattern recognition -> baseline score /100,
  plus a comparison with **LASI peers of the same age band in the user's own state** (falls back to the national
  sample for states with too few LASI respondents).
- **Cognitive Games** - Memory Matching, Sequence Memory, Picture Recall, Object Recognition, Pattern Recognition,
  Word Memory, **Stroop Colours, N-back, Trail Making, Tower of Hanoi, Digit Span Backward** - with adaptive difficulty and hints.
  Hard is locked until it is earned (see 5e).
- **Memory Assistant** - reminders (voice + alert banner), family photos with names, daily activity guide.
- **Progress** - the person's own accuracy trend and per-game stats.
- **Reports** - caregiver dashboard: trend chart, per-game stats, decline/inactivity alerts, notes, CSV export.
- **Resources** - caregiving tips, national helplines, and a short usage guide.
- **About** - what the app does, data sources, and the medical disclaimer.
- **Data & Model** - dataset stats, existing ML ensemble comparison, separate ANN/MLP test metrics and confusion matrix,
  feature importance, and the LASI norms table with a **state selector** covering all 36 states/UTs.

UI languages: English, Hindi, Assamese (labels + text-to-speech).

## 4. Data sources
| Dataset | Rows | Use |
|---|---|---|
| Kaggle Alzheimer's Disease Data | 2,149 | Trains and tunes the risk-screening models |
| Harmonized LASI Wave 1 (A.3), USC Gateway to Global Aging | 65,914 (all India, self-respondents, age 45+) | Age-band cognition norms per state, used for peer comparison in the Assessment tab and the Data & Model tab |

LASI has no dementia diagnosis, so it is **not** used to train the ML model - only for norms/peer comparison.
The 150 MB source file `H_LASI_a3.sav` is not bundled; rerun `scripts/build_lasi_norms.py` (needs
`pip install pyreadstat`) against your own copy to regenerate `data/lasi_cognition.csv` and `data/lasi_norms.json`.
The app's 5-word recall test is scaled to LASI's 10-word recall scale for comparison (an approximation).

## 5. API reference
| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | server / ML status |
| GET | `/api/dataset/summary`, `/api/dataset/preview?n=` | dataset stats, existing ML model metrics |
| GET | `/api/ann/summary` | ANN training status, held-out test metrics and confusion matrix |
| POST | `/api/ann/predict` | prediction from the separately trained ANN model |
| GET | `/api/lasi/norms`, `/api/lasi/states` | LASI age-band norms, all-India state list |
| POST / GET | `/api/users`, `/api/users/<id>` | profiles (state stored as `region`) |
| POST | `/api/assessment` | baseline score + ML indicator + LASI peer comparison |
| POST | `/api/sessions` | save a game session |
| GET | `/api/recommend?user_id=` | next game + adaptive difficulty |
| GET | `/api/dashboard?user_id=` | analytics, alerts, recent activity (used by Home/Progress/Reports) |
| GET/POST/DELETE | `/api/reminders` | reminders |
| POST | `/api/feedback` | caregiver notes |
| GET | `/api/sessions.csv?user_id=` | gameplay export |

## 5a. ANN / MLP deep-learning experiment
The ANN is an additional model and does **not** replace the current soft-voting ensemble used by the app. It uses the same ten features
(`Age`, `MMSE`, `FunctionalAssessment`, `ADL`, `MemoryComplaints`, `BehavioralProblems`, `Confusion`, `Disorientation`,
`DifficultyCompletingTasks`, `Forgetfulness`) and the `Diagnosis` target from the Kaggle dataset.

From the project root, run:

```bash
python scripts/train_ann.py
```

This creates `data/model/ann_model.joblib` and `data/model/ann_metrics.json`. The script uses a stratified 80/20 train/test split,
fits median imputation and standardization inside a training-only pipeline, and trains an MLP with 64- and 32-neuron ReLU hidden layers.
It reports **Accuracy, Precision, Recall, F1-score and a 2x2 confusion matrix** (no ROC-AUC). Training is manual and does not block Flask startup.
After training, refresh the **Data & Model** tab to see the metrics. The saved model can be called using `POST /api/ann/predict` with all ten
feature names in a JSON object; `GET /api/ann/summary` returns the training status and stored test metrics.

Example request body (use values from your dataset/test case, not as medical advice):

```json
{
  "Age": 70, "MMSE": 20, "FunctionalAssessment": 5, "ADL": 4,
  "MemoryComplaints": 1, "BehavioralProblems": 0, "Confusion": 1,
  "Disorientation": 1, "DifficultyCompletingTasks": 1, "Forgetfulness": 1
}
```

The current held-out test result is a software experiment, not evidence of clinical accuracy or diagnosis. Do not compare it as if it were a clinical screening test.

## 5b. Model tuning
`python scripts/tune_models.py` runs RandomizedSearchCV (5-fold stratified CV, scored on F1) for six models using only the 80% training split, then
scores the untouched 20% test split once. Reported metrics: **Accuracy, Precision, Recall, F1-Score**. Best settings are stored in `backend/ml.py` (`TUNED`) and the
full log in `data/tuning_results.json`. The live risk indicator is a soft-voting ensemble of the tuned Random Forest, Gradient Boosting and XGBoost models.
See the Data & Model tab for the current before/after numbers.

## 5b-2. Train once, reuse
The final model is trained **once** and saved to `data/model/final_model.joblib` (already included in this zip). The app loads this file at start-up (under a second),
so it does not train again on every run. It retrains and re-saves automatically only if the dataset, the settings in `backend/ml.py` (`TUNED`) or the library versions change.
To retrain by hand: `python scripts/train_final.py`.

## 5c. User workflow
![MemCare+ user workflow](docs/workflow_diagram.png)

Open the app, then sign up (create a profile with name, age, language and region) or log in by choosing a saved profile. There is no password.
The baseline assessment gives a score and a risk indicator (tuned ensemble plus LASI peer norms). The app then recommends a game and difficulty,
the user plays, the session is saved and the difficulty is updated, and the result screen shows accuracy, response time and the next level.
Saved sessions feed the caregiver dashboard (trends, alerts, CSV export).

## 5d. Users and data (all stored in the database, not in the browser)
- Every user, game result, assessment breakdown, reminder, family photo and emergency number is saved in `backend/app.db`, so it looks the same in **any browser**.
- On the Home page the **Saved users** list shows everyone. **Open** switches to that user. **+ Add new user** never removes anyone.
- **Clear data** keeps the user but wipes their games, reminders, photos and assessment. **Delete** removes only that one user and their own data.
- **Download backup** saves all users to `memcare_backup.json`. **Restore from backup** merges that file back (restored users get new ids, nothing is overwritten).
- Upgrading from an older copy of this project: copy your old `backend/app.db` into the new folder's `backend/` folder. Old databases are upgraded automatically and no user is lost.
- The Baseline Assessment used to freeze on the word-recall step (its buttons were looked up in the games card). Fixed; starting a game or assessment again also cancels any unfinished earlier one, so the app can no longer get stuck.

## 5e. Difficulty levels and the locked "hard" level
Every game uses the same easy / medium / hard engine (`next_difficulty` in `backend/app.py`). Hard can frustrate people with dementia, so it is **locked per game**:
- A new player starts on easy (or medium if the baseline score is 75+). **Never hard.**
- **Hard opens only after the last 3 sessions of that game in a row were each ABOVE 85%** on medium or hard (exactly 85% does not count; easy sessions do not count).
  The rule lives in `HARD_ACC` and `HARD_STREAK` at the top of the engine, so it is easy to change.
- Once on hard, the player stays there while the last hard session is at least 70%. A weaker hard session sends them back to medium and locks hard again.
- Easy -> medium when the average of the last sessions is 85%+; medium -> easy when it falls below 50% (unchanged from before).
- The Games tab shows each game's level and its progress (`🔒 hard 1/3` or `🔓 hard open`). Choosing "hard" by hand on a locked game plays medium instead and
  explains why. The server enforces the same rule when a session is saved, so hard cannot be forced.

New games: **Stroop Colours** (tap the ink colour, not the word), **N-back** (1-back, 2-back on hard), **Trail Making** (1-2-3..., on hard 1-A-2-B...),
**Tower of Hanoi** (2 / 3 / 4 discs; score = best possible moves / moves used) and **Digit Span Backward** (type the digits in reverse order).

## 5f. Digit entry (assessment and Digit Span Backward)
The Digit Span step of the Baseline Assessment used a plain text box that sometimes did not show the typed digits. It now uses an on-screen number pad
(1-9, 0, delete and OK, 12 keys) with a display that shows the digits as they are entered (`4 7 _ _`). The real keyboard works too: 0-9, Backspace and Enter.
Digit Span Backward uses the same pad.

## 6. Troubleshooting
| Problem | Fix |
|---|---|
| "Python was not found" | Install Python and tick **Add to PATH**; open a **new** window. Try `py` instead of `python`. |
| `pip install` fails | Check internet; run `python -m pip install --upgrade pip`, then retry. |
| Port 5000 busy | Automatic: the app picks the next free port (read the URL printed in the window). |
| Page says "Cannot reach the backend" | The server window was closed - run `run.bat` again. |
| scikit-learn won't install | App still runs; only the ML % shows "n/a". |
| Reset all data | Stop the server, delete `backend/app.db`. |
| Any other error | Open `logs/app.log` and send its last lines. |

## 7. Limitations & future work
- The Kaggle dataset is synthetic; baseline score is mapped to MMSE/ADL-like scales (needs clinical validation).
- Accuracy on this dataset plateaus near 95% (more features or engineered features did not help); LSTM/GRU and CNN still need real gameplay data.
- LASI provides cognition norms, not a diagnosis; a handful of small states/UTs fall back to national norms when
  their own LASI sample is under ~60 respondents.
- Single-machine prototype: no login/authentication; game content is English (UI labels/voice are localized).

## 5b. LSTM / GRU sequence-learning experiment (real gameplay only)
This optional experiment uses the existing SQLite `sessions` table (`user_id`, `game`, `difficulty`, `correct`, `wrong`, `accuracy`, `avg_rt_ms`, `attempts`, `completed`, `duration_s`, `ts`). It does not use the Alzheimer's patient CSV as if it were a time series and does not generate synthetic game sessions.

1. Start the app and use it to record real game sessions for multiple users.
2. The current readiness gate requires at least 20 users with six or more sessions each, 100 built sequences, and at least 20 examples in each target class. These conservative gates are minimums, not a guarantee that data is scientifically sufficient.
3. Install the optional dependency in a Python environment compatible with your Python version: `python -m pip install -r requirements-sequence.txt`.
4. From the project root run `python scripts/train_sequence_model.py`. If the data gate fails, training is skipped and the reason is shown. The app does not train this model during startup.
5. When trained, the script compares LSTM and GRU using validation F1 and reports final metrics once on held-out users. User IDs, not individual session rows, are split across train/validation/test to avoid the same user's overlapping sequences leaking across splits.

The task is to estimate whether a user's **next game session accuracy is at least 70%**, using the preceding five sessions. The 70% cutoff is an adjustable operational label for game performance, not a clinical threshold. Results must not be interpreted as dementia diagnosis, cognitive decline, or treatment efficacy. Report accuracy, precision, recall, F1 and confusion matrix only; ROC-AUC is not used.

New API: `GET /api/sequence/summary` reports data readiness and, once genuinely trained, held-out metrics. `POST /api/sequence/predict/<user_id>` estimates next-session game performance only when a trained model is available and that user has at least five saved sessions. The LSTM/GRU model is separate from the existing ML ensemble and ANN model.

## Login, profile ownership and Admin recovery

This updated version adds username/password accounts, role-based Admin controls, profile ownership, Admin credential settings, and a recovery-key flow. Before deployment, read [`AUTH_SETUP.md`](AUTH_SETUP.md) and configure the required Render environment variables. Back up the existing SQLite database first; legacy profiles remain unassigned until Admin assigns their verified owners.

### Persistent real-session data for research

Completed game sessions are saved in SQLite and are used for the optional LSTM/GRU sequence model. For Render, configure a Persistent Disk and set `DATABASE_PATH=/var/data/app.db` (after planning migration of any existing database). Admins can view collection readiness in the profile dashboard and download a pseudonymized research-session CSV. See `AUTH_SETUP.md` for backup, Render persistence, privacy, and training instructions. Train only on real sessions: `python scripts/train_sequence_model.py --input data/research_game_sessions.csv`. The sequence model requires at least 20 users with 6+ sessions each plus additional sequence/class-balance gates; 20 accounts alone are not enough.
