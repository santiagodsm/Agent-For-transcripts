#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Activate venv if present
if [ -f ".venv/bin/activate" ]; then
  source .venv/bin/activate
fi

echo "Starting MeetingMind..."

# 1. FastAPI backend (port 8000)
uvicorn TranscriptAgent.api.server:app --host 0.0.0.0 --port 8000 --reload --log-config TranscriptAgent/api/log_config.yaml &
API_PID=$!
echo "  API server started (pid $API_PID) → http://localhost:8000"

# 2. React file panel dev server (port 5173)
if [ -d "ui/components/file_panel/node_modules" ]; then
  (cd ui/components/file_panel && npm run dev) &
  PANEL_PID=$!
  echo "  File panel started (pid $PANEL_PID) → http://localhost:5173"
else
  echo "  File panel not built yet — run: cd ui/components/file_panel && npm install && npm run dev"
  PANEL_PID=""
fi

# 3. Chainlit chat UI (port 8080)
sleep 1
chainlit run ui/app.py --host 0.0.0.0 --port 8080 &
CHAINLIT_PID=$!
echo "  Chainlit started (pid $CHAINLIT_PID) → http://localhost:8080"

echo ""
echo "MeetingMind is running at http://localhost:8080"
echo "Press Ctrl+C to stop all services."

cleanup() {
  echo "Stopping services..."
  kill $API_PID $CHAINLIT_PID 2>/dev/null
  [ -n "$PANEL_PID" ] && kill $PANEL_PID 2>/dev/null
  exit 0
}
trap cleanup INT TERM

wait
