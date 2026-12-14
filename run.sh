#!/usr/bin/env bash
# Backend (8000) ve arayüz (5173) birlikte açılır
set -e
cd "$(dirname "$0")"
PY=backend/.venv/Scripts/python; [ -x "$PY" ] || PY=backend/.venv/bin/python; [ -x "$PY" ] || PY=python
(cd backend && ../$PY -m uvicorn app.main:app --port 8000) &
(cd frontend && npm run dev -- --host 127.0.0.1) &
wait
