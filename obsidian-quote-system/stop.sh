#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_DIR="$PROJECT_DIR/.run"

stop_service() {
  local name="$1"
  local marker="$2"
  local pid_file="$RUN_DIR/$name.pid"
  [[ -f "$pid_file" ]] || return 0

  local pid
  pid="$(cat "$pid_file")"
  if kill -0 "$pid" 2>/dev/null; then
    local command
    command="$(ps -p "$pid" -o args= 2>/dev/null || true)"
    local process_dir
    process_dir="$(readlink "/proc/$pid/cwd" 2>/dev/null || true)"
    if [[ "$command" == *"$marker"* && "$process_dir" == "$PROJECT_DIR" ]]; then
      kill "$pid"
      echo "Stopped $name (PID $pid)."
    else
      echo "PID $pid no longer belongs to this $name service."
    fi
  fi
  rm -f "$pid_file"
}

stop_service frontend "http.server 21796"
stop_service backend "uvicorn app.main:app"
echo "Project services stopped."
