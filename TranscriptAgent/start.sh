#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Activate venv if present
if [ -f ".venv/bin/activate" ]; then
  source .venv/bin/activate
fi

# Kill anything already on our ports
for port in 8000 8080 5173; do
  pids=$(lsof -ti :$port 2>/dev/null) && kill $pids 2>/dev/null && echo "  Cleared port $port" || true
done
sleep 1

echo "Starting MeetingMind..."

# 1. FastAPI backend (port 8000)
uvicorn TranscriptAgent.api.server:app --host 0.0.0.0 --port 8000 --reload \
  --log-config api/log_config.yaml &
API_PID=$!
echo "  API server    → http://localhost:8000"

# 2. React file panel dev server (port 5173)
if [ -d "ui/components/file_panel/node_modules" ]; then
  (cd ui/components/file_panel && npm run dev --silent) &
  PANEL_PID=$!
  echo "  File panel    → http://localhost:5173"
else
  echo "  File panel not installed — run: cd ui/components/file_panel && npm install"
  PANEL_PID=""
fi

# 3. Chainlit chat UI (port 8080) — wait for API to be ready first
echo "  Waiting for API..."
for i in $(seq 1 15); do
  curl -sf http://localhost:8000/tree > /dev/null 2>&1 && break
  sleep 1
done

chainlit run ui/app.py --host 0.0.0.0 --port 8080 &
CHAINLIT_PID=$!
echo "  Chainlit      → http://localhost:8080"

echo ""
echo "MeetingMind is running at http://localhost:8080"
echo "Press Ctrl+C to stop all services."

cleanup() {
  echo ""
  echo "Stopping services..."
  kill $API_PID $CHAINLIT_PID 2>/dev/null
  [ -n "$PANEL_PID" ] && kill $PANEL_PID 2>/dev/null
  exit 0
}
trap cleanup INT TERM

wait
