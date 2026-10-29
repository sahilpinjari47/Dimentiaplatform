# Account login, Admin access and recovery setup

This project update adds username/password registration, signed login tokens, profile ownership, Admin-only profile management, Admin credential changes, and recovery using a secret stored in the backend environment.

## Important behavior

- Normal users register with a unique username and a password of at least 10 characters.
- Passwords are stored as Werkzeug password hashes, not plaintext.
- A normal account can create one profile and can access only its own profile/game data.
- Admin can view/manage all profiles, assign existing profiles to an account, and download/restore the full backup.
- Existing profiles in an older SQLite database have `account_id = NULL` after migration. They remain visible to Admin and are not exposed to regular accounts until Admin assigns an owner in the Admin profile list.
- Admin recovery uses `ADMIN_RECOVERY_KEY`. Keep this secret outside GitHub and outside frontend code.
- Login tokens expire after 12 hours. Changing/resetting Admin credentials invalidates existing Admin tokens.

## Render environment variables

In Render, open the backend service → **Environment** and set these variables:

- `AUTH_SECRET_KEY` — a long random secret, at least 32 random bytes.
- `ADMIN_RECOVERY_KEY` — a separate long random secret (at least 24 characters; use 40+ random characters).
- `ADMIN_USERNAME` — the initial Admin username, for example `platformadmin`.
- `ADMIN_PASSWORD` — the initial Admin password, at least 12 characters.
- `FRONTEND_ORIGIN` — `https://dimentiaplatform-frontend.vercel.app`

Generate safe secrets locally with Python, for example:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Run that command separately for `AUTH_SECRET_KEY` and `ADMIN_RECOVERY_KEY`; do not reuse the same value. Never commit actual secrets to GitHub.

The initial Admin account is created from `ADMIN_USERNAME` and `ADMIN_PASSWORD` only if the database does not already contain an Admin. Changing these environment variables later does not overwrite an existing Admin account; use the Admin recovery screen instead.

After setting variables, save changes and redeploy the Render backend.

## Admin recovery

On the login screen, click **Admin recovery**, then enter:

1. The exact `ADMIN_RECOVERY_KEY` configured in Render.
2. The new Admin username.
3. A new Admin password of at least 12 characters.

After a successful reset, log in with the new credentials. The recovery key is never stored in the browser or database. Anyone who obtains this key could reset the Admin account, so keep it in a password manager.

## Change Admin credentials while logged in

Log in as Admin, open **Account Settings**, and enter the new username, current password, and optional new password. Leave the new password blank to keep the existing password. A changed password must be at least 12 characters.

## Existing profiles and database persistence

Back up your current SQLite database before deployment. The schema migration adds `accounts` and a nullable `users.account_id` column without intentionally deleting existing profiles. Admin can assign legacy profiles to the correct account using the **Assign owner** selector. Do not assign a profile until you have verified its actual owner.

If the Render service uses an ephemeral filesystem, SQLite data can be lost on redeploy/restart. Configure a Render persistent disk for the database path or move to a managed persistent database before relying on this for real user data. Keep regular backups.

## Frontend/backend deployment

The frontend calls `https://dimentiaplatform.onrender.com/api` when hosted outside localhost and includes the login token on API requests. If your deployment URLs change, update the API base URL in `frontend/app.js` and set `FRONTEND_ORIGIN` to the exact Vercel origin.

Deploy backend and frontend code together. Test with two regular accounts and one Admin:

- User A cannot read User B's profile by changing the profile ID.
- Regular accounts cannot access Admin endpoints or full backup/restore.
- Admin can see all profiles and assign a profile owner.
- Admin recovery fails with a wrong recovery key and works with the configured key.

## Real user-data collection and persistence (important for the 20-user study)

The app records a real row in `sessions` whenever a cognitive game session is completed. Stored fields include the profile ID, game, difficulty, correct/wrong counts, accuracy, average response time, attempts, completion flag, duration, and timestamp. Baseline assessment results and profile details are stored separately in `users`. The Admin dashboard now displays account/profile/session counts and sequence-model readiness, and provides an Admin-only **Download research game-session CSV** action. The CSV omits names, ages, regions, usernames, and emails; participant IDs are pseudonymized for research export.

### Keep SQLite data after Render restarts/redeploys

1. In Render, open the backend Web Service and add a Persistent Disk (for example, mount path `/var/data`). Availability and pricing depend on the Render plan.
2. Under Environment, set `DATABASE_PATH=/var/data/app.db`.
3. Redeploy the backend. The app creates the database file at this path if it does not exist.
4. Before changing the path on an existing live database, download the Admin full backup and plan a migration/copy of the existing SQLite database to the mounted disk. Simply changing `DATABASE_PATH` starts a new database at the new location; it does not automatically copy old data.
5. Keep regular Admin backups. Never commit the database, real user data, passwords, or secrets to GitHub.

### Collect and train from real sessions

- Each participant must register, create their own profile, and play games. Accounts alone do not create training rows.
- The sequence model currently requires at least 20 distinct users with 6 or more sessions each, at least 100 generated sequences, and at least 20 examples in each next-session accuracy class. These are conservative project readiness gates, not a guarantee that 20 people will be statistically sufficient for a research claim.
- Admin can download the pseudonymized CSV from the Admin profile dashboard.
- From the project root, install `requirements-sequence.txt` in a TensorFlow-compatible Python environment, then run `python scripts/train_sequence_model.py --input data/research_game_sessions.csv` after placing the downloaded CSV at that path.
- Alternatively, with access to the persistent SQLite database, set `DATABASE_PATH` to that file and run `python scripts/train_sequence_model.py`.
- Training refuses to proceed when the real data does not meet the readiness checks. It does not fabricate sessions. The target is next-game accuracy >= 70%, not a dementia diagnosis or clinical outcome.

### Privacy

Collect only data needed for the study, explain the collection to participants and obtain appropriate consent. Restrict Admin access, protect backups, and do not share raw identifiable cognitive or health-related data. The research CSV uses pseudonymous participant IDs, but it can still be sensitive and must be handled securely.
