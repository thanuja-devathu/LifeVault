#!/usr/bin/env bash
# Shared by start.sh, stop.sh, scripts/backup.sh and scripts/restore.sh (source it, do not run it).
# Provides configuration loading, terminal and rotating setup-file logging, and error trapping.
# The caller sets SCRIPT_COMPONENT (the component name shown in every log line) before sourcing.

if (( BASH_VERSINFO[0] < 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] < 2) )); then
  echo "ERROR: Bash 4.2 or newer is required (found ${BASH_VERSION}). On macOS: brew install bash" >&2
  exit 1
fi

set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_FILE="$ROOT/config.env"
LOG_PATH=""
FATAL_LOGGED=0
LOG_WRITE_WARNED=0

# ---------------------------------------------------------------- logging
# Line format: <ISO-8601 timestamp> <LEVEL> <component>: <message>   (levels: DEBUG INFO WARN ERROR FATAL)
emit() { # emit LEVEL COMPONENT MESSAGE...
  local level="$1" component="$2" timestamp line
  shift 2
  printf -v timestamp '%(%Y-%m-%dT%H:%M:%S%z)T' -1
  timestamp="${timestamp:0:22}:${timestamp:22:2}"
  printf -v line '%s %-5s %s: %s' "$timestamp" "$level" "$component" "$*"
  if [[ "$level" == INFO || "$level" == DEBUG ]]; then printf '%s\n' "$line"; else printf '%s\n' "$line" >&2; fi
  [[ -n "$LOG_PATH" ]] || return 0
  if ! (
    flock -x 9 &&
      rotate_log &&
      printf '%s\n' "$line" >> "$LOG_PATH"
  ) 9>>"$LOG_PATH.lock" 2>/dev/null && (( LOG_WRITE_WARNED == 0 )); then
    LOG_WRITE_WARNED=1
    printf '%s WARN  %s: cannot write to the log file %s\n' "$timestamp" "$SCRIPT_COMPONENT" "$LOG_PATH" >&2
  fi
  return 0
}

log_info()  { emit INFO "$SCRIPT_COMPONENT" "$*"; }
log_warn()  { emit WARN "$SCRIPT_COMPONENT" "$*"; }
log_error() { emit ERROR "$SCRIPT_COMPONENT" "$*"; }

fatal() { # log a FATAL line to terminal and file, then stop with a non-zero status
  FATAL_LOGGED=1
  emit FATAL "$SCRIPT_COMPONENT" "$*"
  exit "${FATAL_STATUS:-1}"
}

log_stream() { # log_stream COMPONENT [LEVEL]: log every line read from stdin
  local component="$1" level="${2:-INFO}" text
  while IFS= read -r text || [[ -n "$text" ]]; do emit "$level" "$component" "$text"; done
}

try_logged() { # try_logged COMPONENT COMMAND...: stream the command's output to the log; return its status
  local component="$1" status=0
  shift
  suspend_error_handling
  "$@" 2>&1 | log_stream "$component"
  status=${PIPESTATUS[0]}
  resume_error_handling
  return "$status"
}

run_logged() { # run_logged COMPONENT COMMAND...: like try_logged, but a failure is fatal
  local component="$1"
  shift
  try_logged "$component" "$@" || fatal "Command failed (exit $?): $*"
}

forward_app_output() { # forward_app_output COMPONENT: stdin from a Python process that logs for itself
  # Lines already in the unified format were written to the log file by the process: show them only.
  # Anything else (tracebacks, interpreter errors) would be lost from the file, so log it as well.
  local component="$1" text
  while IFS= read -r text || [[ -n "$text" ]]; do
    if [[ "$text" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]+[+-][0-9]{2}:[0-9]{2}[[:space:]] ]]; then
      printf '%s\n' "$text"
    else
      emit WARN "$component" "$text"
    fi
  done
}

run_app_command() { # run_app_command COMPONENT COMMAND...: for Python modules that use the unified logger
  local component="$1" status=0
  shift
  suspend_error_handling
  "$@" 2>&1 | forward_app_output "$component"
  status=${PIPESTATUS[0]}
  resume_error_handling
  (( status == 0 )) || fatal "Command failed (exit $status): $*"
}

on_unexpected_error() { # ERR trap: report the failing command unless fatal() already did
  local status=$? line_number="$1"
  trap - ERR
  (( FATAL_LOGGED == 1 )) || emit FATAL "$SCRIPT_COMPONENT" "Unexpected failure (exit $status) at line $line_number: $BASH_COMMAND"
  exit "$status"
}
trap 'on_unexpected_error $LINENO' ERR

# While a command's failure is inspected and reported by us, neither errexit nor the ERR trap may fire.
suspend_error_handling() { set +e; trap - ERR; }
resume_error_handling() { set -e; trap 'on_unexpected_error $LINENO' ERR; }

# ---------------------------------------------------------------- configuration
resolve_path() { # relative paths are relative to the repository root
  [[ "$1" == /* ]] && printf '%s\n' "$1" || printf '%s\n' "$ROOT/${1#./}"
}

size_to_bytes() { # 10MB -> 10485760 (B, KB, MB, GB; a bare number is bytes)
  local text="${1^^}" number unit
  [[ "$text" =~ ^([0-9]+)(B|KB|MB|GB)?$ ]] || return 1
  number="$((10#${BASH_REMATCH[1]}))"; unit="${BASH_REMATCH[2]:-B}"
  case "$unit" in
    B) echo "$number" ;; KB) echo $((number * 1024)) ;; MB) echo $((number * 1024 * 1024)) ;; GB) echo $((number * 1024 * 1024 * 1024)) ;;
  esac
}

use_log_file_from_config() { # derive the setup log path from LOG_DIR/LOG_FILE
  local directory="${LOG_DIR:-./data/logs}" name="${LOG_FILE:-lifevault.log}"
  [[ "$name" != */* ]] || name="lifevault.log"
  command -v flock > /dev/null 2>&1 || fatal "The flock utility is required for safe setup log rotation. Install it with your system package manager."
  name="setup-$name"
  directory="$(resolve_path "$directory")"
  if mkdir -p "$directory" 2>/dev/null && : >> "$directory/$name" 2>/dev/null; then
    LOG_PATH="$directory/$name"
  else
    LOG_PATH=""
    log_warn "Cannot create the log file in $directory; logging to the terminal only"
  fi
}

load_config() { # parse config.env strictly; variables already set in the environment win
  local setup_logging="${1:-true}"
  [[ -f "$CONFIG_FILE" ]] || { [[ "$setup_logging" == false ]] || use_log_file_from_config; fatal "Configuration file not found: $CONFIG_FILE. Copy config.env.example to config.env and edit it."; }
  [[ -r "$CONFIG_FILE" ]] || { [[ "$setup_logging" == false ]] || use_log_file_from_config; fatal "Configuration file is not readable: $CONFIG_FILE"; }
  local line key value line_number=0 problems=()
  while IFS= read -r line || [[ -n "$line" ]]; do
    line_number=$((line_number + 1))
    line="${line%$'\r'}"
    [[ "$line" =~ ^[[:space:]]*(#.*)?$ ]] && continue
    if [[ "$line" =~ ^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
      key="${BASH_REMATCH[1]}"; value="${BASH_REMATCH[2]}"
      value="${value%"${value##*[![:space:]]}"}"
      [[ -z "${!key+x}" ]] && export "$key=$value"
    else
      problems+=("config.env line $line_number: expected KEY=value or a # comment")
    fi
  done < "$CONFIG_FILE"
  [[ "$setup_logging" == false ]] || use_log_file_from_config
  if (( ${#problems[@]} > 0 )); then
    local problem
    for problem in "${problems[@]}"; do emit ERROR "$SCRIPT_COMPONENT" "$problem"; done
    fatal "config.env is malformed (${#problems[@]} problem(s) above)"
  fi
}

rotate_log() { # rotate LOG_PATH when it reached LOG_MAX_FILE_SIZE, keeping LOG_MAX_BACKUP_FILES files
  [[ -n "$LOG_PATH" && -f "$LOG_PATH" ]] || return 0
  local limit size backups="${LOG_MAX_BACKUP_FILES:-5}" index
  limit="$(size_to_bytes "${LOG_MAX_FILE_SIZE:-10MB}")" || return 0
  (( limit >= 1024 )) || return 0
  [[ "$backups" =~ ^[0-9]+$ ]] && (( backups <= 100 )) || return 0
  size="$(stat -c %s "$LOG_PATH" 2>/dev/null || stat -f %z "$LOG_PATH")"
  (( size >= limit )) || return 0
  rm -f "$LOG_PATH.$backups"
  for ((index = backups - 1; index >= 1; index--)); do
    [[ -f "$LOG_PATH.$index" ]] && mv "$LOG_PATH.$index" "$LOG_PATH.$((index + 1))"
  done
  if (( backups >= 1 )); then mv "$LOG_PATH" "$LOG_PATH.1"; else : > "$LOG_PATH"; fi
  return 0
}
