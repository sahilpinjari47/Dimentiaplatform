"""Flask backend: serves the frontend + REST API (SQLite storage, ML, adaptive recommendations)."""
import csv, io, json, logging, os, socket, sqlite3, threading, time, webbrowser, secrets, re
from datetime import datetime, timedelta
from flask import Flask, jsonify, request, Response, g
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
import ml
import ann as ann_model
import sequence_model as sequence_model

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.abspath(os.environ.get("DATABASE_PATH", os.path.join(BASE, "app.db")))
os.makedirs(os.path.dirname(DB), exist_ok=True)
app = Flask(__name__, static_folder=os.path.join(BASE, "..", "frontend"), static_url_path="")
AUTH_SECRET = os.environ.get("AUTH_SECRET_KEY") or secrets.token_hex(32)
TOKEN_SERIALIZER = URLSafeTimedSerializer(AUTH_SECRET, salt="ner-cognitive-auth-v1")
TOKEN_MAX_AGE = 60 * 60 * 12  # 12 hours
FRONTEND_ORIGIN = os.environ.get("FRONTEND_ORIGIN", "https://dimentiaplatform-frontend.vercel.app")

@app.after_request
def add_cors_headers(response):
    origin = request.headers.get("Origin")
    if origin == FRONTEND_ORIGIN:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    return response
os.makedirs(os.path.join(BASE, "..", "logs"), exist_ok=True)
logging.basicConfig(filename=os.path.join(BASE, "..", "logs", "app.log"), level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
GAMES = ["matching", "sequence", "recall", "object", "pattern", "word",
         "stroop", "nback", "trail", "hanoi", "digitback"]
LEVELS = ["easy", "medium", "hard"]


def q(sql, args=(), one=False, write=False, _retries=3):
    # timeout + WAL reduce "database is locked" errors (common when the project folder
    # lives inside OneDrive/Dropbox/Google Drive sync, which briefly locks files on write)
    for attempt in range(_retries):
        try:
            con = sqlite3.connect(DB, timeout=15); con.row_factory = sqlite3.Row
            cur = con.execute(sql, args)
            if write:
                con.commit(); rid = cur.lastrowid; con.close(); return rid
            rows = [dict(r) for r in cur.fetchall()]; con.close()
            return (rows[0] if rows else None) if one else rows
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower() and attempt < _retries - 1:
                logging.warning(f"DB locked, retrying ({attempt + 1}/{_retries}): {sql[:60]}")
                time.sleep(0.4 * (attempt + 1)); continue
            logging.exception(f"DB error on: {sql[:80]}")
            raise


def init_db():
    con = sqlite3.connect(DB, timeout=15)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user', created TEXT NOT NULL, token_version INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, account_id INTEGER, name TEXT, age INT, language TEXT, region TEXT,
        baseline REAL, risk REAL, level TEXT, created TEXT);
    CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, user_id INT, game TEXT, difficulty TEXT,
        correct INT, wrong INT, accuracy REAL, avg_rt_ms REAL, attempts INT, completed INT, duration_s REAL, ts TEXT);
    CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY, user_id INT, text TEXT, time TEXT, category TEXT, done INT DEFAULT 0);
    CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, user_id INT, author TEXT, message TEXT, ts TEXT);
    CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY, user_id INT, name TEXT, img TEXT);
    """)
    # older databases: add the columns that moved from the browser into the database
    cols = {r[1] for r in con.execute("PRAGMA table_info(users)")}
    for col, declaration in (("subscores", "TEXT"), ("emergency", "TEXT"), ("account_id", "INTEGER")):
        if col not in cols:
            con.execute(f"ALTER TABLE users ADD COLUMN {col} {declaration}")
    account_cols = {r[1] for r in con.execute("PRAGMA table_info(accounts)")}
    if "token_version" not in account_cols:
        con.execute("ALTER TABLE accounts ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1")
    con.execute("CREATE INDEX IF NOT EXISTS idx_users_account_id ON users(account_id)")
    con.commit(); con.close()
    # Bootstrap one Admin only when no Admin exists. Set these in Render Environment.
    admin_name = os.environ.get("ADMIN_USERNAME", "").strip()
    admin_pass = os.environ.get("ADMIN_PASSWORD", "")
    if admin_name and admin_pass and len(admin_pass) >= 12:
        existing = q("SELECT id FROM accounts WHERE role='admin' ORDER BY id LIMIT 1", one=True)
        if not existing:
            q("INSERT OR IGNORE INTO accounts(username,password_hash,role,created) VALUES(?,?,?,?)",
              (admin_name, generate_password_hash(admin_pass), "admin", now()), write=True)


now = lambda: datetime.now().isoformat(timespec="seconds")
mean = lambda xs: sum(xs) / len(xs) if xs else 0


# ---------- authentication, roles and account recovery ----------
PUBLIC_AUTH_PATHS = {"/api/health", "/api/auth/register", "/api/auth/login", "/api/admin/recover"}
PUBLIC_READ_PREFIXES = ("/api/dataset/", "/api/ann/summary", "/api/lasi/")

def issue_token(account):
    return TOKEN_SERIALIZER.dumps({"account_id": account["id"], "role": account["role"], "username": account["username"], "token_version": account.get("token_version", 1)})

def account_from_token():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    try:
        payload = TOKEN_SERIALIZER.loads(header[7:], max_age=TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    account = q("SELECT id,username,role,token_version FROM accounts WHERE id=?", (payload.get("account_id"),), one=True)
    if not account or account["token_version"] != payload.get("token_version", 1):
        return None
    return account

def is_admin():
    return bool(getattr(g, "account", None) and g.account["role"] == "admin")

def owns_profile(uid):
    if is_admin(): return True
    if not getattr(g, "account", None): return False
    return bool(q("SELECT id FROM users WHERE id=? AND account_id=?", (uid, g.account["id"]), one=True))

@app.before_request
def authenticate_api_requests():
    if request.method == "OPTIONS":
        return Response(status=204)
    if not request.path.startswith("/api/") or request.path in PUBLIC_AUTH_PATHS:
        return None
    if request.path.startswith(PUBLIC_READ_PREFIXES):
        return None
    g.account = account_from_token()
    if not g.account:
        return jsonify(error="Please log in to continue.", code="authentication_required"), 401
    if request.path in ("/api/export", "/api/import") and not is_admin():
        return jsonify(error="Admin access required."), 403
    # Every authenticated /api/admin/* endpoint is Admin-only (recovery is exempt above).
    if request.path.startswith("/api/admin/") and not is_admin():
        return jsonify(error="Admin access required."), 403
    # Profile endpoints: regular users may only read/edit their own profile; only Admin may delete/clear other profiles.
    m = re.match(r"^/api/users/(\d+)(?:/clear)?$", request.path)
    if m and not owns_profile(int(m.group(1))):
        return jsonify(error="You do not have access to this profile."), 403
    # Sequence prediction uses the profile ID in the URL path.
    seq_match = re.match(r"^/api/sequence/predict/(\d+)$", request.path)
    if seq_match and not owns_profile(int(seq_match.group(1))):
        return jsonify(error="You do not have access to this profile."), 403
    # Any explicit user_id in query/body must refer to a profile owned by this account (unless Admin).
    if not is_admin():
        uid = request.args.get("user_id")
        if uid is None and request.is_json:
            payload = request.get_json(silent=True) or {}
            uid = payload.get("user_id")
        if uid is not None:
            try: valid = owns_profile(int(uid))
            except (TypeError, ValueError): valid = False
            if not valid:
                return jsonify(error="You do not have access to this profile."), 403
        # Resource IDs must belong to one of the caller's profiles.
        if request.path.startswith("/api/reminders/") and request.path.rsplit("/",1)[-1].split("/")[0].isdigit():
            rid = int(request.path.split("/api/reminders/",1)[1].split("/",1)[0])
            row = q("SELECT user_id FROM reminders WHERE id=?", (rid,), one=True)
            if row and not owns_profile(row["user_id"]): return jsonify(error="Access denied."), 403
        if request.path.startswith("/api/people/") and request.path.rsplit("/",1)[-1].isdigit():
            row = q("SELECT user_id FROM people WHERE id=?", (int(request.path.rsplit("/",1)[-1]),), one=True)
            if row and not owns_profile(row["user_id"]): return jsonify(error="Access denied."), 403
    return None

@app.post("/api/auth/register")
def register_account():
    d = request.get_json(silent=True) or {}
    username = str(d.get("username", "")).strip()
    password = str(d.get("password", ""))
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
        return jsonify(error="Username must be 3–32 characters: letters, numbers, dot, underscore or hyphen."), 400
    if len(password) < 10:
        return jsonify(error="Password must be at least 10 characters."), 400
    if q("SELECT id FROM accounts WHERE username=? COLLATE NOCASE", (username,), one=True):
        return jsonify(error="That username is already taken."), 409
    aid = q("INSERT INTO accounts(username,password_hash,role,created) VALUES(?,?,?,?)",
             (username, generate_password_hash(password), "user", now()), write=True)
    account = q("SELECT id,username,role FROM accounts WHERE id=?", (aid,), one=True)
    return jsonify(token=issue_token(account), account=account), 201

@app.post("/api/auth/login")
def login_account():
    d = request.get_json(silent=True) or {}
    username = str(d.get("username", "")).strip()
    password = str(d.get("password", ""))
    account = q("SELECT * FROM accounts WHERE username=? COLLATE NOCASE", (username,), one=True)
    if not account or not check_password_hash(account["password_hash"], password):
        return jsonify(error="Invalid username or password."), 401
    public = {"id": account["id"], "username": account["username"], "role": account["role"], "token_version": account.get("token_version", 1)}
    return jsonify(token=issue_token(public), account=public)

@app.post("/api/admin/recover")
def recover_admin():
    """Reset the Admin username/password using a secret stored only in hosting environment."""
    recovery_key = os.environ.get("ADMIN_RECOVERY_KEY", "")
    if len(recovery_key) < 24:
        return jsonify(error="Admin recovery is not configured. Set ADMIN_RECOVERY_KEY (at least 24 characters) in the backend environment."), 503
    d = request.get_json(silent=True) or {}
    if not secrets.compare_digest(str(d.get("recovery_key", "")), recovery_key):
        time.sleep(0.8)
        return jsonify(error="Recovery key is incorrect."), 403
    username = str(d.get("username", "")).strip()
    password = str(d.get("password", ""))
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username) or len(password) < 12:
        return jsonify(error="Choose a 3–32 character username and a password of at least 12 characters."), 400
    admin = q("SELECT id FROM accounts WHERE role='admin' ORDER BY id LIMIT 1", one=True)
    if admin:
        duplicate = q("SELECT id FROM accounts WHERE username=? COLLATE NOCASE AND id<>?", (username, admin["id"]), one=True)
        if duplicate: return jsonify(error="That username is already in use."), 409
        q("UPDATE accounts SET username=?,password_hash=?,token_version=token_version+1 WHERE id=?", (username, generate_password_hash(password), admin["id"]), write=True)
    else:
        q("INSERT INTO accounts(username,password_hash,role,created) VALUES(?,?,?,?)", (username, generate_password_hash(password), "admin", now()), write=True)
    logging.warning("Admin credentials were reset using the recovery key")
    return jsonify(ok=True, message="Admin credentials reset. Log in with the new username and password.")

@app.get("/api/admin/accounts")
def list_accounts_for_admin():
    return jsonify(q("SELECT id,username,role,created FROM accounts ORDER BY role DESC,username COLLATE NOCASE"))

@app.put("/api/admin/profiles/<int:uid>/owner")
def assign_profile_owner(uid):
    d = request.get_json(silent=True) or {}
    if not q("SELECT id FROM users WHERE id=?", (uid,), one=True):
        return jsonify(error="Profile not found."), 404
    owner = d.get("account_id")
    if owner in (None, ""):
        q("UPDATE users SET account_id=NULL WHERE id=?", (uid,), write=True)
    else:
        try: owner = int(owner)
        except (TypeError, ValueError): return jsonify(error="Invalid account ID."), 400
        if not q("SELECT id FROM accounts WHERE id=?", (owner,), one=True):
            return jsonify(error="Account not found."), 404
        q("UPDATE users SET account_id=? WHERE id=?", (owner, uid), write=True)
    return jsonify(ok=True, profile=q("SELECT id,account_id,name FROM users WHERE id=?", (uid,), one=True))

@app.put("/api/admin/credentials")
def change_admin_credentials():
    d = request.get_json(silent=True) or {}
    account = q("SELECT * FROM accounts WHERE id=? AND role='admin'", (g.account["id"],), one=True)
    if not account or not check_password_hash(account["password_hash"], str(d.get("current_password", ""))):
        return jsonify(error="Current password is incorrect."), 403
    username = str(d.get("username", account["username"])).strip()
    password = str(d.get("new_password", ""))
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username): return jsonify(error="Username must be 3–32 valid characters."), 400
    duplicate = q("SELECT id FROM accounts WHERE username=? COLLATE NOCASE AND id<>?", (username, account["id"]), one=True)
    if duplicate: return jsonify(error="That username is already in use."), 409
    if password and len(password) < 12: return jsonify(error="New password must be at least 12 characters."), 400
    q("UPDATE accounts SET username=?,password_hash=?,token_version=token_version+1 WHERE id=?",
      (username, generate_password_hash(password) if password else account["password_hash"], account["id"]), write=True)
    updated = q("SELECT id,username,role,token_version FROM accounts WHERE id=?", (account["id"],), one=True)
    return jsonify(token=issue_token(updated), account=updated, ok=True)

@app.errorhandler(Exception)
def on_error(e):
    if isinstance(e, HTTPException):
        return jsonify(error=e.description), e.code
    logging.exception("Unhandled error")
    return jsonify(error="Server error - see logs/app.log"), 500


@app.get("/api/health")
def health():
    return jsonify(status="ok", ml_ready=ml.ML_OK, time=now())


@app.get("/")
def index():
    return app.send_static_file("index.html")


# ---------- dataset / model ----------
@app.get("/api/dataset/summary")
def ds_summary():
    return jsonify(ml.dataset_summary())


# ---------- optional ANN / MLP deep-learning model ----------
@app.get("/api/ann/summary")
def ann_summary():
    """Return ANN training status, held-out test metrics and confusion matrix."""
    return jsonify(ann_model.summary())


@app.get("/api/sequence/summary")
def sequence_summary():
    """Show sequence-model readiness; never trains or fabricates data at server startup."""
    sequence_model.DB_PATH = DB
    return jsonify(sequence_model.summary())


@app.get("/api/admin/data-collection")
def admin_data_collection():
    """Admin-only overview of real profile and gameplay data collected so far."""
    sequence_model.DB_PATH = DB
    summary = sequence_model.summary()
    readiness = summary.get("readiness", {})
    return jsonify(
        account_count=(q("SELECT COUNT(*) AS n FROM accounts", one=True) or {}).get("n", 0),
        profile_count=(q("SELECT COUNT(*) AS n FROM users", one=True) or {}).get("n", 0),
        assigned_profile_count=(q("SELECT COUNT(*) AS n FROM users WHERE account_id IS NOT NULL", one=True) or {}).get("n", 0),
        unassigned_profile_count=(q("SELECT COUNT(*) AS n FROM users WHERE account_id IS NULL", one=True) or {}).get("n", 0),
        session_count=(q("SELECT COUNT(*) AS n FROM sessions", one=True) or {}).get("n", 0),
        users_with_sessions=(q("SELECT COUNT(DISTINCT user_id) AS n FROM sessions WHERE user_id IS NOT NULL", one=True) or {}).get("n", 0),
        readiness=readiness,
        model_status=summary.get("status", "unknown"),
        model_message=summary.get("message", "")
    )


@app.get("/api/admin/training-sessions.csv")
def admin_training_sessions_csv():
    """Export real game-session rows for research; participant IDs are pseudonymized."""
    rows = q("SELECT id,user_id,game,difficulty,correct,wrong,accuracy,avg_rt_ms,attempts,completed,duration_s,ts "
             "FROM sessions WHERE user_id IS NOT NULL ORDER BY user_id,ts,id")
    participant_ids = {}
    out = io.StringIO()
    # Column names match sequence_data.read_sessions; user_id is pseudonymized and no names/emails are exported.
    fields = ["id", "user_id", "game", "difficulty", "correct", "wrong", "accuracy", "avg_rt_ms",
              "attempts", "completed", "duration_s", "ts"]
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        uid = str(row.pop("user_id"))
        if uid not in participant_ids:
            participant_ids[uid] = f"participant_{len(participant_ids) + 1:04d}"
        writer.writerow({"id": row.pop("id"), "user_id": participant_ids[uid], **row})
    return Response(out.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=research_game_sessions.csv",
                             "Cache-Control": "no-store"})


@app.post("/api/sequence/predict/<int:uid>")
def sequence_predict(uid):
    sequence_model.DB_PATH = DB
    try:
        return jsonify(sequence_model.predict_user(uid))
    except FileNotFoundError as exc:
        return jsonify(error=str(exc), status="not_trained"), 503
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except Exception:
        logging.exception("Sequence-model prediction failed")
        return jsonify(error="Sequence-model prediction failed; see logs/app.log"), 500


@app.post("/api/ann/predict")
def ann_predict():
    """Run an ANN prediction from the ten named input features; does not alter the live ML ensemble."""
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(ann_model.predict(payload))
    except FileNotFoundError as exc:
        return jsonify(error=str(exc), status="not_trained"), 503
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except Exception:
        logging.exception("ANN prediction failed")
        return jsonify(error="ANN prediction failed; see logs/app.log"), 500


@app.get("/api/lasi/norms")
def lasi():
    return jsonify(ml.lasi_norms() or {})


@app.get("/api/lasi/states")
def lasi_states():
    n = ml.lasi_norms() or {}
    return jsonify(states=n.get("state_list", []), sample_sizes={k: v["n"] for k, v in n.get("states", {}).items()})


@app.get("/api/dataset/preview")
def ds_preview():
    return jsonify(ml.preview(int(request.args.get("n", 10))))


# ---------- users ----------
USER_TABLES = ("sessions", "reminders", "feedback", "people")


@app.get("/api/users")
def list_users():
    """All saved users, newest first, so any browser can pick an existing user instead of creating a new one."""
    if is_admin():
        rows = q("SELECT u.id,u.account_id,u.name,u.age,u.language,u.region,u.baseline,u.level,u.created,(SELECT COUNT(*) FROM sessions s WHERE s.user_id=u.id) AS sessions FROM users u ORDER BY u.id DESC")
    else:
        rows = q("SELECT u.id,u.account_id,u.name,u.age,u.language,u.region,u.baseline,u.level,u.created,(SELECT COUNT(*) FROM sessions s WHERE s.user_id=u.id) AS sessions FROM users u WHERE u.account_id=? ORDER BY u.id DESC", (g.account["id"],))
    return jsonify(rows)


@app.post("/api/users")
def create_user():
    d = request.json or {}
    name = str(d.get("name", "")).strip()
    if not name:
        return jsonify(error="Please enter a name."), 400
    owner_id = d.get("account_id") if is_admin() and d.get("account_id") else g.account["id"]
    if not is_admin() and q("SELECT id FROM users WHERE account_id=?", (g.account["id"],), one=True):
        return jsonify(error="Your account already has a profile. Open your existing profile instead."), 409
    if owner_id and not q("SELECT id FROM accounts WHERE id=?", (owner_id,), one=True): return jsonify(error="Account not found."), 404
    uid = q("INSERT INTO users(account_id,name,age,language,region,created) VALUES(?,?,?,?,?,?)",
            (owner_id, name, int(d.get("age", 65)), d.get("language", "en"), d.get("region", "Assam"), now()), write=True)
    return jsonify(q("SELECT * FROM users WHERE id=?", (uid,), one=True))


@app.get("/api/users/<int:uid>")
def get_user(uid):
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    return (jsonify(u), 200) if u else (jsonify(error="not found"), 404)


@app.put("/api/users/<int:uid>")
def update_user(uid):
    d = request.json or {}
    if not q("SELECT id FROM users WHERE id=?", (uid,), one=True):
        return jsonify(error="not found"), 404
    for col in ("name", "age", "region", "language", "emergency"):
        if col in d:
            v = int(d[col]) if col == "age" else str(d[col]).strip()
            q(f"UPDATE users SET {col}=? WHERE id=?", (v, uid), write=True)
    return jsonify(q("SELECT * FROM users WHERE id=?", (uid,), one=True))


@app.delete("/api/users/<int:uid>")
def delete_user(uid):
    """Delete ONE user and only that user's own data. Other users are not touched."""
    if not q("SELECT id FROM users WHERE id=?", (uid,), one=True):
        return jsonify(error="not found"), 404
    for t in USER_TABLES:
        q(f"DELETE FROM {t} WHERE user_id=?", (uid,), write=True)
    q("DELETE FROM users WHERE id=?", (uid,), write=True)
    return jsonify(ok=True)


@app.post("/api/users/<int:uid>/clear")
def clear_user_data(uid):
    """Keep the user but wipe gameplay, reminders, feedback, photos and the baseline (start fresh)."""
    if not q("SELECT id FROM users WHERE id=?", (uid,), one=True):
        return jsonify(error="not found"), 404
    for t in USER_TABLES:
        q(f"DELETE FROM {t} WHERE user_id=?", (uid,), write=True)
    q("UPDATE users SET baseline=NULL, risk=NULL, level=NULL, subscores=NULL WHERE id=?", (uid,), write=True)
    return jsonify(q("SELECT * FROM users WHERE id=?", (uid,), one=True))


# ---------- family photos (stored in the database, not in the browser) ----------
@app.get("/api/people")
def people():
    return jsonify(q("SELECT * FROM people WHERE user_id=? ORDER BY id", (request.args["user_id"],)))


@app.post("/api/people")
def add_person():
    d = request.json
    q("INSERT INTO people(user_id,name,img) VALUES(?,?,?)", (d["user_id"], d["name"], d["img"]), write=True)
    return jsonify(ok=True)


@app.delete("/api/people/<int:pid>")
def del_person(pid):
    q("DELETE FROM people WHERE id=?", (pid,), write=True); return jsonify(ok=True)


# ---------- backup / restore of all user data ----------
@app.get("/api/export")
def export_all():
    data = {t: q(f"SELECT * FROM {t}") for t in ("users",) + USER_TABLES}
    data["exported"] = now()
    return Response(json.dumps(data), mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=memcare_backup.json"})


@app.post("/api/import")
def import_all():
    """Merge a backup file. Imported users get new ids, so nothing already in the database is overwritten."""
    d = request.json or {}
    if not isinstance(d.get("users"), list):
        return jsonify(error="This does not look like a MemCare+ backup file."), 400
    idmap = {}
    for u in d["users"]:
        idmap[u["id"]] = q("INSERT INTO users(name,age,language,region,baseline,risk,level,created,subscores,emergency) "
                           "VALUES(?,?,?,?,?,?,?,?,?,?)",
                           (u.get("name"), u.get("age"), u.get("language"), u.get("region"), u.get("baseline"), u.get("risk"),
                            u.get("level"), u.get("created"), u.get("subscores"), u.get("emergency")), write=True)
    n = {"users": len(idmap)}
    cols = {"sessions": "game,difficulty,correct,wrong,accuracy,avg_rt_ms,attempts,completed,duration_s,ts",
            "reminders": "text,time,category,done", "feedback": "author,message,ts", "people": "name,img"}
    for t, c in cols.items():
        names = c.split(","); n[t] = 0
        for r in d.get(t, []):
            if r.get("user_id") in idmap:
                q(f"INSERT INTO {t}(user_id,{c}) VALUES(?,{','.join('?' * len(names))})",
                  (idmap[r["user_id"]],) + tuple(r.get(k) for k in names), write=True); n[t] += 1
    return jsonify(ok=True, imported=n)


# ---------- baseline assessment ----------
@app.post("/api/assessment")
def assessment():
    d = request.json; uid = d["user_id"]; s = d["scores"]  # each score 0..1
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    score = 100 * (0.30 * s["recall"] + 0.25 * s["attention"] + 0.20 * s["reaction"] + 0.25 * s["pattern"])
    frac = score / 100
    risk = ml.predict_risk(u["age"], round(frac * 30, 1), round(frac * 10, 1), round(frac * 10, 1), d.get("flags", {}))
    level = "Good" if score >= 75 else "Mild concern" if score >= 50 else "Needs support"
    q("UPDATE users SET baseline=?, risk=?, level=?, subscores=? WHERE id=?",
      (round(score, 1), None if risk is None else round(risk, 3), level, json.dumps(s), uid), write=True)
    return jsonify(baseline=round(score, 1), risk=None if risk is None else round(risk, 3), level=level,
                   start_difficulty="medium" if score >= 75 else "easy",
                   peer=ml.peer_compare(u["age"], s["recall"], u["region"]),
                   disclaimer="Screening indicator only - not a medical diagnosis. Please consult a doctor.")


# ---------- gameplay sessions ----------
@app.post("/api/sessions")
def add_session():
    d = request.get_json(silent=True) or {}
    required = ("user_id", "game", "difficulty", "correct", "wrong")
    if any(k not in d for k in required):
        return jsonify(error="Missing required gameplay fields."), 400
    try:
        uid, c, w = int(d["user_id"]), int(d["correct"]), int(d["wrong"])
    except (TypeError, ValueError):
        return jsonify(error="Invalid user ID or game counters."), 400
    if c < 0 or w < 0 or c + w > 100000:
        return jsonify(error="Game counters must be non-negative and within a valid range."), 400
    game = str(d["game"])
    if game not in GAMES:
        return jsonify(error="Unknown game type."), 400
    diff = str(d["difficulty"]).lower()
    if diff not in LEVELS:
        return jsonify(error="Unknown difficulty level."), 400
    if not q("SELECT id FROM users WHERE id=?", (uid,), one=True):
        return jsonify(error="Profile not found."), 404
    acc = c / (c + w) if c + w else 0
    if diff == "hard":   # defence in depth: hard can never be saved unless it has been earned for this game
        prev = q("SELECT * FROM sessions WHERE user_id=? AND game=? ORDER BY id DESC LIMIT ?", (uid, game, HARD_STREAK))
        if not hard_unlocked(prev):
            diff = "medium"
    try:
        avg_rt_ms = max(0.0, float(d.get("avg_rt_ms", 0) or 0))
        duration_s = max(0.0, float(d.get("duration_s", 0) or 0))
        attempts = max(0, int(d.get("attempts", c + w)))
        completed = 1 if int(d.get("completed", 1)) else 0
    except (TypeError, ValueError):
        return jsonify(error="Invalid gameplay timing or attempt values."), 400
    q("INSERT INTO sessions(user_id,game,difficulty,correct,wrong,accuracy,avg_rt_ms,attempts,completed,duration_s,ts) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
      (uid, game, diff, c, w, acc, avg_rt_ms, attempts, completed, duration_s, now()), write=True)
    return jsonify(accuracy=round(acc, 3), difficulty=diff)


@app.get("/api/sessions.csv")
def sessions_csv():
    rows = q("SELECT * FROM sessions WHERE user_id=? ORDER BY id", (request.args["user_id"],))
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(rows[0].keys()) if rows else ["empty"]); w.writeheader(); w.writerows(rows)
    return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=gameplay_sessions.csv"})


# ---------- personalised recommendation / adaptive difficulty ----------
HARD_ACC = 0.85      # every one of the last HARD_STREAK sessions must be ABOVE this accuracy
HARD_STREAK = 3      # "lagatar" = this many sessions in a row (newest first), none of them on easy
HARD_STAY = 0.70     # once on hard, stay there only while the last hard session is at least this accurate


def hard_streak(rows):
    """How many of the newest sessions in a row are above 85% on medium/hard (max HARD_STREAK)."""
    n = 0
    for r in rows[:HARD_STREAK]:
        if r["accuracy"] > HARD_ACC and r["difficulty"] != "easy":
            n += 1
        else:
            break
    return n


def hard_unlocked(rows):
    """rows newest-first for ONE game. Hard opens only after a clean streak above 85%;
    a player already on hard keeps it while still doing reasonably well, so it never feels like a trap."""
    if not rows:
        return False
    if hard_streak(rows) >= HARD_STREAK:
        return True
    return rows[0]["difficulty"] == "hard" and rows[0]["accuracy"] >= HARD_STAY


def next_difficulty(rows, start):
    """rows newest-first for ONE game. Same easy/medium/hard engine as before, with a locked hard level.
    A new player starts on easy or medium (never hard)."""
    if not rows:
        return start
    if hard_unlocked(rows):
        return "hard"
    last = rows[:3]; avg = mean([r["accuracy"] for r in last]); cur = rows[0]["difficulty"]
    if cur == "hard":                  # slipped below the stay-on-hard line: step back, hard is locked again
        return "medium"
    if cur == "easy":
        return "medium" if (avg >= .85 and len(last) >= 2) else "easy"
    return "easy" if avg < .5 else "medium"


@app.get("/api/recommend")
def recommend():
    uid = int(request.args["user_id"]); u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    start = "medium" if (u and (u["baseline"] or 0) >= 75) else "easy"
    rows = q("SELECT * FROM sessions WHERE user_id=? ORDER BY id DESC", (uid,))
    per, stats, unlocked, progress = {}, {}, {}, {}
    for g in GAMES:
        gr = [r for r in rows if r["game"] == g]
        per[g] = next_difficulty(gr, start)
        unlocked[g] = hard_unlocked(gr); progress[g] = hard_streak(gr)
        stats[g] = {"sessions": len(gr), "acc": mean([r["accuracy"] for r in gr[:3]]) if gr else None}
    recent = [r["game"] for r in rows[:6]]
    order = sorted(GAMES, key=lambda g: (recent.count(g), stats[g]["acc"] if stats[g]["acc"] is not None else 1))
    nxt = order[0]
    last = next((r for r in rows if r["game"] == nxt), None)
    hint = bool(last and last["accuracy"] < .5)
    msg = ("Take your time - hints are on. Try to remember by making a story." if hint else
           "You are doing well! Let's try something new." if rows else "Welcome! Let's begin with an easy game.")
    plan = sorted([g for g in GAMES if stats[g]["acc"] is not None], key=lambda g: stats[g]["acc"])[:3] or order[:3]
    return jsonify(next_game=nxt, difficulty=per, hint=hint, message=msg, training_plan=plan,
                   hard_unlocked=unlocked, hard_progress=progress, hard_rule={"accuracy": HARD_ACC, "streak": HARD_STREAK})


# ---------- caregiver dashboard ----------
@app.get("/api/dashboard")
def dashboard():
    uid = int(request.args["user_id"])
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    rows = q("SELECT * FROM sessions WHERE user_id=? ORDER BY id", (uid,))
    alerts = []
    if len(rows) >= 6:
        a = mean([r["accuracy"] for r in rows[-3:]]); b = mean([r["accuracy"] for r in rows[-6:-3]])
        if b - a > .15: alerts.append(f"Performance decline: accuracy fell from {b:.0%} to {a:.0%} over the last 3 sessions.")
    if rows and datetime.now() - datetime.fromisoformat(rows[-1]["ts"]) > timedelta(days=2):
        alerts.append("No games played in the last 2 days.")
    if not rows: alerts.append("No gameplay yet.")
    by_game = {}
    for g in GAMES:
        gr = [r for r in rows if r["game"] == g]
        if gr: by_game[g] = {"sessions": len(gr), "accuracy": round(mean([r["accuracy"] for r in gr]), 3),
                             "avg_rt_ms": round(mean([r["avg_rt_ms"] for r in gr if r["avg_rt_ms"]]) or 0)}
    days = {r["ts"][:10] for r in rows}
    return jsonify(user=u, total_sessions=len(rows), active_days=len(days),
                   avg_accuracy=round(mean([r["accuracy"] for r in rows]), 3),
                   trend=[{"n": i + 1, "acc": round(r["accuracy"], 3), "game": r["game"]} for i, r in enumerate(rows[-30:])],
                   by_game=by_game, alerts=alerts,
                   recent=[{"game": r["game"], "ts": r["ts"], "accuracy": round(r["accuracy"], 3),
                            "completed": bool(r["completed"]), "difficulty": r["difficulty"]} for r in rows[-6:][::-1]],
                   feedback=q("SELECT * FROM feedback WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)))


@app.post("/api/feedback")
def feedback():
    d = request.json
    q("INSERT INTO feedback(user_id,author,message,ts) VALUES(?,?,?,?)", (d["user_id"], d.get("author", "Caregiver"), d["message"], now()), write=True)
    return jsonify(ok=True)


# ---------- reminders ----------
@app.get("/api/reminders")
def reminders():
    return jsonify(q("SELECT * FROM reminders WHERE user_id=? ORDER BY time", (request.args["user_id"],)))


@app.post("/api/reminders")
def add_reminder():
    d = request.json
    q("INSERT INTO reminders(user_id,text,time,category) VALUES(?,?,?,?)", (d["user_id"], d["text"], d["time"], d.get("category", "Routine")), write=True)
    return jsonify(ok=True)


@app.post("/api/reminders/<int:rid>/toggle")
def toggle_reminder(rid):
    q("UPDATE reminders SET done=1-done WHERE id=?", (rid,), write=True); return jsonify(ok=True)


@app.delete("/api/reminders/<int:rid>")
def del_reminder(rid):
    q("DELETE FROM reminders WHERE id=?", (rid,), write=True); return jsonify(ok=True)


def free_port(start):
    for p in range(start, start + 20):
        with socket.socket() as sk:
            if sk.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return start


# Ensure schema migrations and initial Admin bootstrap also run under production WSGI servers.
init_db()

if __name__ == "__main__":
    print("Loading the saved model (it is trained only once) ...")
    try:
        ml.get()
    except Exception as e:
        logging.exception("Model init failed"); print("WARNING: model init failed:", e)
    port = free_port(int(os.environ.get("PORT", 5000)))
    url = f"http://localhost:{port}"
    print(f"\n  READY  ->  open  {url}   (press Ctrl+C to stop)\n")
    if not os.environ.get("NO_BROWSER"):
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host="0.0.0.0", port=port, debug=False)
