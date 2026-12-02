#!/usr/bin/env bash
# Stops only the processes started by ./start.sh (found through the PID files in DATA_DIR/run).
SCRIPT_COMPONENT="stop.sh"
# shellcheck source=scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/scripts/common.sh"
load_config

RUN_DIR="$(resolve_path "${DATA_DIR:-./data}")/run"
LOCK_FILE="$RUN_DIR/start.lock"
stopped=0
unverified=0

is_start_script() {
  local pid="$1" command_line
  [[ "$pid" =~ ^[0-9]+$ ]] || return 1
  if [[ -r "/proc/$pid/cmdline" && -e "/proc/$pid/cwd" ]]; then
    [[ "$(readlink -f "/proc/$pid/cwd")" == "$ROOT" ]] || return 1
    command_line="$(tr '\0' ' ' < "/proc/$pid/cmdline")"
    [[ "$command_line" =~ (^|[[:space:]])([^[:space:]]*/)?start\.sh([[:space:]]|$) ]]
  else
    command_line="$(ps -p "$pid" -o args= 2>/dev/null)" || return 1
    [[ "$command_line" == *"$ROOT/start.sh"* ]]
  fi
}

is_running() {
  local process_state
  kill -0 "$1" 2> /dev/null || return 1
  process_state="$(ps -p "$1" -o stat= 2> /dev/null)" || return 1
  [[ "${process_state//[[:space:]]/}" != Z* ]]
}

if [[ -f "$LOCK_FILE" ]]; then
  launcher_pid="$(cat "$LOCK_FILE")"
  if [[ -n "$launcher_pid" ]] && is_running "$launcher_pid" && is_start_script "$launcher_pid"; then
    log_info "Stopping the LifeVault launcher (PID $launcher_pid)..."
    kill -TERM "$launcher_pid"
    for _ in $(seq 1 100); do is_running "$launcher_pid" || break; sleep 0.2; done
    is_running "$launcher_pid" && fatal "The launcher (PID $launcher_pid) did not stop within 20 seconds"
    stopped=1
  fi
fi

for service in api web ollama; do
  pid_file="$RUN_DIR/$service.pid"
  [[ -f "$pid_file" ]] || continue
  service_pid="$(cat "$pid_file")"
  if [[ "$service_pid" =~ ^[0-9]+$ ]] && is_running "$service_pid"; then
    log_warn "Cannot verify ownership of $service PID $service_pid; no signal was sent. Inspect it before stopping it manually."
    unverified=1
  else
    rm -f "$pid_file"
  fi
done
(( unverified == 0 )) || fatal "Some recorded processes could not be verified; their PID files were retained."
rm -f "$LOCK_FILE"
if (( stopped == 1 )); then log_info "Stopped"; else log_info "Nothing to stop"; fi
