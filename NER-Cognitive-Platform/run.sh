#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
case "$(pwd)" in
  *"Dropbox"*|*"Google Drive"*|*"OneDrive"*)
    echo "[WARNING] This folder is inside a cloud-sync folder (Dropbox/Google Drive/OneDrive)."
    echo "Sync tools can briefly lock the database file, causing saves to silently fail."
    echo "If saving doesn't work, move this folder outside any synced directory and rerun."
    ;;
esac
PY=$(command -v python3 || command -v python) || { echo "Python 3.9+ is required"; exit 1; }
[ -d venv ] || "$PY" -m venv venv
venv/bin/python -m pip install -q --upgrade pip
venv/bin/python -m pip install -q -r requirements.txt
exec venv/bin/python backend/app.py
