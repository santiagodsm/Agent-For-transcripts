#!/usr/bin/env bash

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Activate venv if present
if [ -f ".venv/bin/activate" ]; then
  source .venv/bin/activate
fi

# ── Kill anything on our ports and wait for them to free ─────────────────────
echo "Clearing ports..."
for port in 8000 8080 5173 5174; do
  pids=$(lsof -ti :$port 2>/dev/null)
  if [ -n "$pids" ]; then
    kill -9 $pids 2>/dev/null
    echo "  Killed process(es) on port $port"
  fi
done
sleep 2   # give OS time to fully release sockets

echo ""
echo "Starting MeetingMind..."

# ── 1. FastAPI backend (port 8000) ────────────────────────────────────────────
uvicorn TranscriptAgent.api.server:app --host 0.0.0.0 --port 8000 --reload \
  --no-access-log &
API_PID=$!
echo "  API server    → http://localhost:8000  (pid $API_PID)"

# ── 2. React file panel (port 5173) ───────────────────────────────────────────
if [ -d "ui/components/file_panel/node_modules" ]; then
  (cd ui/components/file_panel && npm run dev -- --port 5173 --strictPort 2>/dev/null) &
  PANEL_PID=$!
  echo "  File panel    → http://localhost:5173  (pid $PANEL_PID)"
else
  echo "  File panel not installed — run: cd ui/components/file_panel && npm install"
  PANEL_PID=""
fi

# ── 3. Wait for API to be ready ───────────────────────────────────────────────
echo "  Waiting for API to be ready..."
for i in $(seq 1 20); do
  curl -sf http://localhost:8000/tree > /dev/null 2>&1 && break
  sleep 1
done

# ── 4. Chainlit chat UI (port 8080) ───────────────────────────────────────────
chainlit run ui/app.py --host 0.0.0.0 --port 8080 &
CHAINLIT_PID=$!
echo "  Chainlit      → http://localhost:8080  (pid $CHAINLIT_PID)"

echo ""
echo "✓ MeetingMind running at http://localhost:8080"
echo "  File panel at  http://localhost:5173"
echo ""
echo "Press Ctrl+C to stop all services."

# ── Cleanup on exit ───────────────────────────────────────────────────────────
cleanup() {
  echo ""
  echo "Stopping services..."
  kill -9 $API_PID $CHAINLIT_PID 2>/dev/null
  [ -n "$PANEL_PID" ] && kill -9 $PANEL_PID 2>/dev/null
  # Kill any child processes spawned by uvicorn --reload
  pkill -9 -f "uvicorn TranscriptAgent.api.server" 2>/dev/null
  pkill -9 -f "chainlit run ui/app.py" 2>/dev/null
  exit 0
}
trap cleanup INT TERM

wait
