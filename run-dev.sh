#!/usr/bin/env bash
set -e
root="$(cd "$(dirname "$0")" && pwd)"

echo "Starting Python backend..."
cd "$root/server"
python -m uvicorn main:app --reload --host 0.0.0.0 --port 4000 &
backend_pid=$!

echo "Starting React frontend..."
cd "$root/client"
npm run dev

kill "$backend_pid" 2>/dev/null || true
