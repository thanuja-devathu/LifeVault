#!/usr/bin/env bash
SCRIPT_COMPONENT="uninstall.sh"
source "$(dirname "${BASH_SOURCE[0]}")/scripts/common.sh"
cd "$ROOT"

[[ $# == 0 ]] || fatal "Usage: bash ./uninstall.sh"
[[ -t 0 ]] || fatal "Uninstall requires an interactive terminal."
load_config false

[[ "${DATABASE_URL:-}" == sqlite:///* ]] || fatal "Uninstall requires the standard SQLite database."
[[ "$(resolve_path "${DATA_DIR:-./data}")" == "$ROOT/data" &&
  "$(resolve_path "${DATABASE_URL#sqlite:///}")" == "$ROOT/data/lifevault.db" &&
  "$(resolve_path "${UPLOAD_DIR:-./data/uploads}")" == "$ROOT/data/uploads" &&
  "$(resolve_path "${FAISS_DIR:-./data/index}")" == "$ROOT/data/index" &&
  "$(resolve_path "${TEMP_DIR:-./data/tmp}")" == "$ROOT/data/tmp" &&
  "$(resolve_path "${MODEL_CACHE_DIR:-./data/models}")" == "$ROOT/data/models" &&
  "$(resolve_path "${HF_HOME:-./data/models/huggingface}")" == "$ROOT/data/models/huggingface" &&
  "$(resolve_path "${LOG_DIR:-./data/logs}")" == "$ROOT/data/logs" ]] ||
  fatal "Uninstall only supports the standard local storage layout. Custom paths were not removed."
for directory in "$ROOT/frontend" "$ROOT/backend"; do
  [[ -d "$directory" && ! -L "$directory" && "$(cd -P -- "$directory" && pwd -P)" == "$directory" ]] ||
    fatal "Uninstall refused: $directory must be a non-symlink project directory."
done

targets=(
  "$ROOT/data" "$ROOT/.venv" "$ROOT/.tools"
  "$ROOT/frontend/node_modules" "$ROOT/frontend/dist"
  "$ROOT/.mypy_cache" "$ROOT/.pytest_cache" "$ROOT/.ruff_cache"
  "$ROOT/backend/lifevault.egg-info"
  "$ROOT/backend/app/__pycache__" "$ROOT/backend/app/api/__pycache__"
  "$ROOT/backend/app/api/v1/__pycache__" "$ROOT/backend/app/core/__pycache__"
  "$ROOT/backend/app/database/__pycache__" "$ROOT/backend/app/database/models/__pycache__"
  "$ROOT/backend/app/database/repositories/__pycache__" "$ROOT/backend/app/evaluation/__pycache__"
  "$ROOT/backend/app/file_search/__pycache__" "$ROOT/backend/app/ingestion/__pycache__"
  "$ROOT/backend/app/ingestion/chunking/__pycache__"
  "$ROOT/backend/app/ingestion/embeddings/__pycache__"
  "$ROOT/backend/app/ingestion/extractors/__pycache__"
  "$ROOT/backend/app/ingestion/jobs/__pycache__"
  "$ROOT/backend/app/question_answering/__pycache__"
  "$ROOT/backend/app/retrieval/__pycache__" "$ROOT/backend/app/retrieval/fusion/__pycache__"
  "$ROOT/backend/app/retrieval/keyword/__pycache__"
  "$ROOT/backend/app/retrieval/reranking/__pycache__"
  "$ROOT/backend/app/retrieval/semantic/__pycache__"
  "$ROOT/backend/app/schemas/__pycache__" "$ROOT/backend/app/services/__pycache__"
  "$ROOT/backend/app/storage/__pycache__" "$ROOT/backend/app/utils/__pycache__"
  "$ROOT/backend/alembic/__pycache__" "$ROOT/backend/alembic/versions/__pycache__"
  "$ROOT/backend/tests/__pycache__" "$ROOT/backend/tests/contract/__pycache__"
  "$ROOT/backend/tests/e2e/__pycache__" "$ROOT/backend/tests/integration/__pycache__"
  "$ROOT/backend/tests/unit/__pycache__"
)

validate_targets() {
  local target parent
  for target in "${targets[@]}"; do
    [[ ! -L "$target" && ( ! -e "$target" || -d "$target" ) ]] ||
      fatal "Uninstall refused: $target must be a directory, not a symbolic link."
    [[ -e "$target" ]] || continue
    parent="${target%/*}"
    [[ "$(cd -P -- "$parent" && pwd -P)" == "$parent" ]] ||
      fatal "Uninstall refused: $parent contains a symbolic link."
  done
  [[ ! -L "$ROOT/config.env" && -f "$ROOT/config.env" ]] ||
    fatal "Uninstall refused: config.env must be a regular file, not a symbolic link."
  [[ -r /proc/self/mountinfo ]] ||
    fatal "Uninstall requires Linux mount information to verify storage safety."
  python3 - "${targets[@]}" <<'PY' ||
import os
import re
import sys

targets = [os.path.abspath(path) for path in sys.argv[1:]]
with open("/proc/self/mountinfo", encoding="utf-8") as mounts:
    for line in mounts:
        mount = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), line.split()[4])
        if any(mount == target or mount.startswith(target + "/") for target in targets):
            sys.stderr.write(f"Refusing to remove a mounted filesystem at {mount}\n")
            sys.exit(1)
PY
    fatal "Uninstall refused because a removal target contains a mounted filesystem."
}

ensure_stopped() {
  local pid_file pid
  [[ ! -L "$ROOT/data/run" ]] || fatal "Cannot verify processes: data/run is a symbolic link."
  for pid_file in "$ROOT/data/run/start.lock" "$ROOT/data/run/api.pid" "$ROOT/data/run/web.pid" "$ROOT/data/run/ollama.pid"; do
    [[ ! -e "$pid_file" && ! -L "$pid_file" ]] && continue
    [[ -f "$pid_file" && ! -L "$pid_file" ]] || fatal "Cannot verify process file $pid_file."
    IFS= read -r pid < "$pid_file" || fatal "Cannot read process file $pid_file."
    [[ "$pid" =~ ^[0-9]+$ && "$pid" != 0 ]] || fatal "Invalid process ID in $pid_file."
    if kill -0 "$pid" 2> /dev/null; then
      fatal "A recorded process is still running (PID $pid). Stop LifeVault and verify it has stopped before uninstalling."
    fi
  done
  command -v python3 > /dev/null 2>&1 ||
    fatal "Python 3 is required to check the service ports before uninstalling."
  python3 - "${APP_HOST:-}" "${APP_PORT:-}" "${FRONTEND_HOST:-}" "${FRONTEND_PORT:-}" <<'PY' ||
import socket
import sys

for host, raw_port in ((sys.argv[1], sys.argv[2]), (sys.argv[3], sys.argv[4])):
    try:
        port = int(raw_port)
        if not host or not 1 <= port <= 65535:
            raise ValueError("invalid host or port")
        with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind((host, port))
    except (OSError, ValueError) as error:
        sys.stderr.write(f"Cannot verify configured service port {raw_port}: {error}\n")
        sys.exit(1)
PY
    fatal "Stop LifeVault and ensure its configured ports are available before uninstalling."
}

command -v python3 > /dev/null 2>&1 || fatal "Python 3 is required to verify uninstall safety."
validate_targets
ensure_stopped
printf '%s\n' "This permanently removes the LifeVault database, uploaded files, backups, logs,"
printf '%s\n' "local models, virtual environment, frontend dependencies and build files."
printf '%s\n' "Configuration, source code, Git history, external backups, Ollama and its models are kept."
printf '%s\n' "Project: $ROOT"
read -r -p 'Type UNINSTALL LIFEVAULT to continue: ' answer || fatal "Uninstall cancelled."
[[ "$answer" == "UNINSTALL LIFEVAULT" ]] || fatal "Uninstall cancelled."
ensure_stopped
validate_targets

for target in "${targets[@]}"; do
  rm -rf -- "$target" || fatal "Could not remove $target. Uninstall is incomplete."
done
log_info "LifeVault data and local installation removed. Configuration, source code and Ollama were retained."
