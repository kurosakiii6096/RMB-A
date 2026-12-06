#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$PROJECT_DIR/.venv"
RUN_DIR="$PROJECT_DIR/.run"
API_PORT="${API_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-21796}"
export API_PORT FRONTEND_PORT

cd "$PROJECT_DIR"
if [[ -f "$PROJECT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$PROJECT_DIR/.env"
  set +a
fi

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  python3 -m venv "$VENV_DIR"
fi
"$VENV_DIR/bin/python" -m pip install -q -r backend/requirements.txt
mkdir -p "$RUN_DIR"

if [[ -f "$RUN_DIR/backend.pid" ]] && kill -0 "$(cat "$RUN_DIR/backend.pid")" 2>/dev/null; then
  echo "Backend already running with PID $(cat "$RUN_DIR/backend.pid")."
  exit 1
fi
if [[ -f "$RUN_DIR/frontend.pid" ]] && kill -0 "$(cat "$RUN_DIR/frontend.pid")" 2>/dev/null; then
  echo "Frontend already running with PID $(cat "$RUN_DIR/frontend.pid")."
  exit 1
fi

"$VENV_DIR/bin/python" - <<'PY'
import socket
import os
import time

ports = (int(os.environ["API_PORT"]), int(os.environ["FRONTEND_PORT"]))
deadline = time.monotonic() + 8
while True:
    busy = []
    for port in ports:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                busy.append(port)
    if not busy:
        break
    if time.monotonic() >= deadline:
        raise SystemExit("Port(s) already in use: " + ", ".join(map(str, busy)))
    time.sleep(0.2)
PY

BASE_ORIGINS="${ALLOWED_ORIGINS:-http://127.0.0.1:21796,http://localhost:21796,http://127.0.0.1:5173,http://localhost:5173}"
API_ORIGINS="$BASE_ORIGINS,http://127.0.0.1:$FRONTEND_PORT,http://localhost:$FRONTEND_PORT"
ALLOWED_ORIGINS="$API_ORIGINS" setsid "$VENV_DIR/bin/python" -m uvicorn app.main:app --app-dir "$PROJECT_DIR/backend" --host 127.0.0.1 --port "$API_PORT" > "$RUN_DIR/backend.log" 2>&1 < /dev/null &
BACKEND_PID=$!
echo "$BACKEND_PID" > "$RUN_DIR/backend.pid"

setsid "$VENV_DIR/bin/python" -m http.server "$FRONTEND_PORT" --bind 127.0.0.1 --directory "$PROJECT_DIR/frontend" > "$RUN_DIR/frontend.log" 2>&1 < /dev/null &
FRONTEND_PID=$!
echo "$FRONTEND_PID" > "$RUN_DIR/frontend.pid"

if ! "$VENV_DIR/bin/python" - <<'PY'
import time
import urllib.request

import os
checks = {
    "API": f"http://127.0.0.1:{os.environ['API_PORT']}/api/v1/health",
    "frontend": f"http://127.0.0.1:{os.environ['FRONTEND_PORT']}/",
}
pending = set(checks)
deadline = time.monotonic() + 20
while pending and time.monotonic() < deadline:
    for name in tuple(pending):
        try:
            with urllib.request.urlopen(checks[name], timeout=1) as response:
                if response.status == 200:
                    pending.remove(name)
        except Exception:
            pass
    if pending:
        time.sleep(0.35)
if pending:
    print("Startup check failed for: " + ", ".join(sorted(pending)))
    raise SystemExit(1)
print("Backend and frontend are ready.")
PY
then
  kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
  rm -f "$RUN_DIR/backend.pid" "$RUN_DIR/frontend.pid"
  echo "See logs in $RUN_DIR for startup errors." >&2
  exit 1
fi

echo "Frontend: http://127.0.0.1:$FRONTEND_PORT/?api=http://127.0.0.1:$API_PORT"
echo "Announcements: http://127.0.0.1:$FRONTEND_PORT/?api=http://127.0.0.1:$API_PORT#disclosures"
echo "Backend:  http://127.0.0.1:$API_PORT/"
echo "API docs: http://127.0.0.1:$API_PORT/docs"
echo "Run ./stop.sh to stop both services."
