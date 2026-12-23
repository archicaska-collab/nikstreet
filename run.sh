#!/usr/bin/env bash
# Собирает фронтенд и запускает сайт на http://127.0.0.1:8000
set -e
cd "$(dirname "$0")/frontend" && npm install && npm run build
cd ../backend && pip install -r requirements.txt && uvicorn app.main:app --port 8000
