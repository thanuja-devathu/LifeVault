#!/usr/bin/env bash
# LifeVault master script. One command does everything:
#   1. validate config.env          4. provision the database (idempotent migrations)
#   2. install runtimes + packages  5. build the web UI
#   3. download models              6. start the API and the web UI
# Every step is logged to the terminal and a setup log derived from config.env. The first failure
# stops the script with a non-zero exit code and a FATAL log line. It never uses sudo.
SCRIPT_COMPONENT="start.sh"
# shellcheck source=scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/scripts/common.sh"
cd "$ROOT"

RUN_DIR="" LOCK_FILE="" TOOLS_DIR="$ROOT/.tools"
SETUP_ONLY=0
RESTORE=0 RESTORE_ZIP=""
RESET=0
CHILD_PIDS=()
CLEANED=0
PYTHON=""

usage() {
  cat <<'EOF'
Usage: ./start.sh [--setup-only | --restore [ZIP] | --reset]

Reads config.env (the only configuration file), installs everything that is missing, prepares the
database and starts LifeVault. Press Ctrl+C or run ./stop.sh to stop it.

  --setup-only   install, migrate and build, but do not start any service
  --restore      prompt for a backup ZIP and confirmation before startup
  --restore ZIP  restore the specified ZIP before startup; keeps the previous vault
  --reset        permanently delete active vault data after typed confirmation; do not start
EOF
}

parse_arguments() {
  while (( $# )); do
    case "$1" in
      --setup-only) SETUP_ONLY=1 ;;
      --reset) RESET=1 ;;
      --restore)
        (( RESTORE == 0 )) || fatal "Specify --restore only once."
        RESTORE=1
        if [[ -n "${2:-}" && "$2" != --* ]]; then
          RESTORE_ZIP="$2"
          shift
        fi
        ;;
      --help | -h) usage; exit 0 ;;
      *) usage >&2; fatal "Unknown option: $1" ;;
    esac
    shift
  done
  (( SETUP_ONLY == 0 || RESTORE == 0 )) || fatal "--restore and --setup-only cannot be combined."
  (( RESET + SETUP_ONLY + RESTORE <= 1 )) || fatal "--reset cannot be combined with setup or restore."
}

reset_vault() {
  local data_dir answer path
  [[ -t 0 ]] || fatal "--reset requires an interactive terminal."
  data_dir="$(resolve_path "${DATA_DIR:-./data}")"
  [[ "$data_dir" != / && "$data_dir" != "$ROOT" && "$data_dir" != "${HOME:-}" &&
    "$(cd -P -- "$data_dir" && pwd -P)" == "$data_dir" ]] ||
    fatal "--reset requires a dedicated, non-symlink DATA_DIR without path aliases."
  [[ "$(resolve_path "${DATABASE_URL#sqlite:///}")" == "$data_dir/lifevault.db" &&
    "$(resolve_path "${UPLOAD_DIR:-./data/uploads}")" == "$data_dir/uploads" &&
    "$(resolve_path "${FAISS_DIR:-./data/index}")" == "$data_dir/index" &&
    "$(resolve_path "${TEMP_DIR:-./data/tmp}")" == "$data_dir/tmp" &&
    "$(resolve_path "${MODEL_CACHE_DIR:-./data/models}")" == "$data_dir/models" &&
    "$(resolve_path "${LOG_DIR:-./data/logs}")" == "$data_dir/logs" ]] ||
    fatal "--reset only supports the standard vault layout under DATA_DIR."
  [[ -x "$ROOT/.venv/bin/python" ]] || fatal "--reset requires an installed LifeVault environment."
  check_ports
  cd -P -- "$data_dir"
  printf 'Permanently delete the active vault at %s?\n' "$data_dir" >&2
  printf 'This deletes uploads, the database, search indexes, and temporary files. Backups, models, logs, and config are kept.\n' >&2
  read -r -p 'Type RESET LIFEVAULT to continue: ' answer || fatal "Reset cancelled."
  [[ "$answer" == "RESET LIFEVAULT" ]] || fatal "Reset cancelled."
  check_ports
  for path in lifevault.db lifevault.db-wal lifevault.db-shm lifevault.db-journal uploads index tmp models logs; do
    [[ ! -L "$path" ]] || fatal "Reset refused: $data_dir/$path is a symbolic link."
  done
  for path in lifevault.db lifevault.db-wal lifevault.db-shm lifevault.db-journal; do
    [[ ! -e "$path" || -f "$path" ]] || fatal "Reset refused: $data_dir/$path is not a regular file."
  done
  for path in uploads index tmp; do
    [[ ! -e "$path" || -d "$path" ]] || fatal "Reset refused: $data_dir/$path is not a directory."
  done
  rm -rf -- ./uploads ./index ./tmp
  rm -f -- ./lifevault.db ./lifevault.db-wal ./lifevault.db-shm ./lifevault.db-journal
  log_info "Active vault reset. Run ./start.sh to create a fresh database and start LifeVault."
}

select_restore_zip() {
  (( RESTORE == 1 )) || return 0
  if [[ -z "$RESTORE_ZIP" ]]; then
    [[ -t 0 ]] || fatal "Provide a backup path: ./start.sh --restore /path/to/backup.zip"
    local answer
    read -r -p "Path to your backup ZIP (on this machine): " RESTORE_ZIP || fatal "Restore cancelled."
    [[ -n "$RESTORE_ZIP" ]] || fatal "Restore cancelled: no backup ZIP chosen."
    read -r -p "Replace the current vault and keep its previous data? [y/N] " answer ||
      fatal "Restore cancelled."
    [[ "$answer" == y || "$answer" == Y ]] || fatal "Restore cancelled."
  fi
  RESTORE_ZIP="$(resolve_path "$RESTORE_ZIP")"
  [[ -f "$RESTORE_ZIP" && -r "$RESTORE_ZIP" ]] || fatal "Cannot read backup ZIP: $RESTORE_ZIP"
}

# ---------------------------------------------------------------- step 1: configuration
validate_config() {
  local problems=() problem log_size
  LOG_LEVEL="${LOG_LEVEL:-}"
  export LOG_LEVEL="${LOG_LEVEL^^}"
  require_nonempty() { [[ -n "${!1:-}" ]] || problems+=("$1 is required but empty or missing"); }
  require_choice() { [[ " ${*:2} " == *" ${!1:-} "* ]] || problems+=("$1 must be one of: ${*:2}"); }
  require_integer() { # name min max
    local value="${!1:-}"
    if [[ ! "$value" =~ ^[0-9]+$ ]] || (( 10#$value < $2 || 10#$value > $3 )); then
      problems+=("$1 must be a whole number from $2 to $3")
    fi
  }
  require_boolean() { [[ -z "${!1:-}" || "${!1}" == true || "${!1}" == false ]] || problems+=("$1 must be true or false"); }

  require_choice APP_ENV development production
  for name in APP_HOST FRONTEND_HOST DATABASE_URL LOG_DIR LOG_FILE API_PREFIX; do require_nonempty "$name"; done
  require_integer APP_PORT 1 65535
  require_integer FRONTEND_PORT 1 65535
  [[ "${APP_PORT:-}" != "${FRONTEND_PORT:-}" ]] || problems+=("APP_PORT and FRONTEND_PORT must differ (both are '${APP_PORT:-}')")
  [[ "${API_PREFIX:-/}" == /* ]] || problems+=("API_PREFIX must start with /")
  [[ "${DATABASE_URL:-sqlite:///}" == sqlite:///* ]] || problems+=("DATABASE_URL must start with sqlite:///")
  require_boolean DATABASE_AUTO_MIGRATE
  require_choice LOG_LEVEL DEBUG INFO WARN WARNING ERROR
  [[ "${LOG_FILE:-x}" != */* ]] || problems+=("LOG_FILE must be a file name without a directory")
  log_size="$(size_to_bytes "${LOG_MAX_FILE_SIZE:-}" 2> /dev/null)" || log_size=0
  (( log_size >= 1024 )) || problems+=("LOG_MAX_FILE_SIZE must be at least 1KB, for example 512KB or 10MB")
  require_integer LOG_MAX_BACKUP_FILES 0 100
  require_integer INGESTION_WORKERS 1 16
  for name in OLLAMA_ENABLED OCR_ENABLED BOOTSTRAP_INSTALL_RUNTIMES BOOTSTRAP_DOWNLOAD_HF_MODELS START_OLLAMA_IF_INSTALLED OLLAMA_AUTO_PULL OLLAMA_AUTO_PULL_VISION; do
    require_boolean "$name"
  done
  if [[ "${OLLAMA_ENABLED:-true}" == true ]]; then
    require_nonempty OLLAMA_MODEL
    [[ "${OLLAMA_BASE_URL:-http://}" == http://* || "${OLLAMA_BASE_URL:-}" == https://* ]] || problems+=("OLLAMA_BASE_URL must start with http:// or https://")
  fi

  if (( ${#problems[@]} > 0 )); then
    for problem in "${problems[@]}"; do emit ERROR "$SCRIPT_COMPONENT" "config.env: $problem"; done
    fatal "Invalid configuration: ${#problems[@]} problem(s) listed above. Fix config.env and run ./start.sh again."
  fi
  log_info "config.env is valid (environment=$APP_ENV, api=$APP_HOST:$APP_PORT, web=$FRONTEND_HOST:$FRONTEND_PORT)"
}

check_platform() {
  case "$(uname -s)" in
    Linux) grep -qi microsoft /proc/version 2>/dev/null && log_info "WSL detected (supported as Linux)" ;;
    Darwin) ;;
    *) fatal "Unsupported operating system '$(uname -s)'. Use Linux, macOS, or Windows through WSL2." ;;
  esac
  command -v curl > /dev/null 2>&1 || fatal "curl is required but not installed. Install it with your package manager (for example: apt install curl)."
  return 0
}

acquire_lock() {
  RUN_DIR="$(resolve_path "${DATA_DIR:-./data}")/run"
  LOCK_FILE="$RUN_DIR/start.lock"
  mkdir -p "$RUN_DIR" || fatal "Cannot create $RUN_DIR; check the permissions of DATA_DIR in config.env"
  if [[ -f "$LOCK_FILE" ]]; then
    local old_pid
    old_pid="$(cat "$LOCK_FILE" 2> /dev/null || true)"
    if [[ -n "$old_pid" ]] && kill -0 "$old_pid" 2> /dev/null; then
      CLEANED=1
      fatal "LifeVault is already running (PID $old_pid). Run ./stop.sh first."
    fi
  fi
  echo $$ > "$LOCK_FILE"
}

cleanup() {
  local status=$?
  trap - INT TERM EXIT
  (( CLEANED == 1 )) && exit "$status"
  CLEANED=1
  if (( ${#CHILD_PIDS[@]} > 0 )); then
    log_info "Stopping services..."
    local pid attempt alive
    for pid in "${CHILD_PIDS[@]}"; do kill -TERM "$pid" 2> /dev/null || true; done
    for attempt in $(seq 1 100); do
      alive=0
      for pid in "${CHILD_PIDS[@]}"; do kill -0 "$pid" 2> /dev/null && alive=1; done
      (( alive == 0 )) && break
      sleep 0.1
    done
    for pid in "${CHILD_PIDS[@]}"; do kill -KILL "$pid" 2> /dev/null || true; done
    log_info "All services stopped"
  fi
  [[ -n "$RUN_DIR" ]] && rm -f "$RUN_DIR"/*.pid "$LOCK_FILE" 2> /dev/null
  exit "$status"
}

# ---------------------------------------------------------------- step 2: runtimes and packages
install_private_python() {
  [[ "${BOOTSTRAP_INSTALL_RUNTIMES:-true}" == true ]] || fatal "Python 3.11 or 3.12 with venv support is required and BOOTSTRAP_INSTALL_RUNTIMES=false. Install Python 3.12 and run ./start.sh again."
  local uv_binary
  uv_binary="$(command -v uv || true)"
  [[ -n "$uv_binary" || ! -x "$TOOLS_DIR/uv/uv" ]] || uv_binary="$TOOLS_DIR/uv/uv"
  if [[ -z "$uv_binary" ]]; then
    fatal "Python 3.11 or 3.12 with venv is required. Install it, or install uv using a trusted package manager so LifeVault can provision a private Python."
  fi
  log_info "Installing a private Python 3.12 into $TOOLS_DIR/python ..."
  run_logged uv env UV_PYTHON_INSTALL_DIR="$TOOLS_DIR/python" "$uv_binary" python install --no-bin 3.12
  PYTHON="$(UV_PYTHON_INSTALL_DIR="$TOOLS_DIR/python" "$uv_binary" python find 3.12)" || fatal "uv could not locate the Python 3.12 it just installed"
}

ensure_python() {
  if [[ -x .venv/bin/python ]]; then
    .venv/bin/python -c 'import sys, venv, ensurepip; sys.exit(0 if (3, 11) <= sys.version_info[:2] < (3, 13) else 1)' \
      || fatal "The existing .venv requires Python 3.11 or 3.12 with venv and ensurepip. Recreate it with a supported Python."
    PYTHON=".venv/bin/python"
    return 0
  fi
  local candidate
  for candidate in python3.12 python3.11 python3; do
    if command -v "$candidate" > /dev/null 2>&1 \
      && "$candidate" -c 'import sys, venv, ensurepip; sys.exit(0 if (3, 11) <= sys.version_info[:2] < (3, 13) else 1)' 2> /dev/null; then
      PYTHON="$candidate"
      break
    fi
  done
  if [[ -z "$PYTHON" ]]; then
    log_warn "No Python 3.11/3.12 with venv support found"
    install_private_python
  fi
  log_info "Using Python: $($PYTHON --version) ($(command -v "$PYTHON" || echo "$PYTHON"))"
}

install_private_node() {
  [[ "${BOOTSTRAP_INSTALL_RUNTIMES:-true}" == true ]] || fatal "Node.js 20.19+ in the 20.x series or 22.12+ with npm is required. Install it and run ./start.sh again."
  local os arch base sums archive expected actual download
  case "$(uname -s)" in Linux) os=linux ;; Darwin) os=darwin ;; esac
  case "$(uname -m)" in x86_64 | amd64) arch=x64 ;; aarch64 | arm64) arch=arm64 ;; *) fatal "No official Node.js build for CPU architecture $(uname -m); install a supported Node.js version manually" ;; esac
  base="https://nodejs.org/dist/latest-v20.x"
  log_info "Downloading Node.js 20 into $TOOLS_DIR/node (no root needed)..."
  sums="$(curl -fsSL "$base/SHASUMS256.txt")" || fatal "Could not download the Node.js checksum list from $base (check your internet connection)"
  archive="$(awk -v suffix="-$os-$arch.tar.gz" 'index($2, suffix) { print $2; exit }' <<< "$sums")"
  [[ -n "$archive" ]] || fatal "No Node.js 20 archive for $os-$arch was listed at $base"
  expected="$(awk -v name="$archive" '$2 == name { print $1 }' <<< "$sums")"
  download="$(mktemp -d)"
  curl -fsSL -o "$download/$archive" "$base/$archive" || fatal "Download failed: $base/$archive"
  actual="$( (sha256sum "$download/$archive" 2> /dev/null || shasum -a 256 "$download/$archive") | cut -d' ' -f1)"
  [[ "$actual" == "$expected" ]] || fatal "Checksum mismatch for $archive (expected $expected, got $actual); not installing it"
  rm -rf "$TOOLS_DIR/node"
  mkdir -p "$TOOLS_DIR/node"
  tar -xzf "$download/$archive" -C "$TOOLS_DIR/node" --strip-components=1 || fatal "Could not unpack $archive"
  rm -rf "$download"
  export PATH="$TOOLS_DIR/node/bin:$PATH"
}

node_is_usable() {
  command -v node > /dev/null 2>&1 && command -v npm > /dev/null 2>&1 \
    && node -e 'const [major, minor] = process.versions.node.split(".").map(Number); process.exit((major === 20 && minor >= 19) || (major === 22 && minor >= 12) || major > 22 ? 0 : 1)' 2> /dev/null
}

ensure_node() {
  if ! node_is_usable && [[ -x "$TOOLS_DIR/node/bin/node" ]]; then
    export PATH="$TOOLS_DIR/node/bin:$PATH"
  fi
  if ! node_is_usable; then
    log_warn "A compatible Node.js version with npm was not found"
    install_private_node
    node_is_usable || fatal "Node.js is still unusable after installation"
  fi
  log_info "Using Node.js $(node --version) and npm $(npm --version)"
}

ensure_ocr() {
  [[ "${OCR_ENABLED:-true}" == true ]] || return 0
  if ! command -v tesseract > /dev/null 2>&1; then
    fatal "OCR_ENABLED=true needs Tesseract. Install it with your system package manager or set OCR_ENABLED=false in config.env."
  fi
  local language part installed
  installed="$(tesseract --list-langs 2> /dev/null || true)"
  for language in ${OCR_LANGUAGES:-eng}; do
    for part in ${language//+/ }; do
      grep -qx "$part" <<< "$installed" || fatal "Tesseract language data '$part' is missing (OCR_LANGUAGES in config.env). Install the package tesseract-ocr-$part or change OCR_LANGUAGES."
    done
  done
  log_info "OCR ready: $(tesseract --version 2>&1 | head -1)"
}

content_hash() { # content_hash FILE...: one hash covering the content of all files
  cat "$@" 2> /dev/null | { sha256sum 2> /dev/null || shasum -a 256; } | cut -d' ' -f1
}

retry_logged() { # retry_logged ATTEMPTS COMPONENT COMMAND...
  local attempts="$1" component="$2" attempt
  shift 2
  for ((attempt = 1; attempt <= attempts; attempt++)); do
    try_logged "$component" "$@" && return 0
    log_warn "Attempt $attempt of $attempts failed: $*"
    sleep $((attempt * 3))
  done
  fatal "Command failed after $attempts attempts: $*"
}

install_python_packages() {
  if [[ ! -x .venv/bin/python ]]; then
    log_info "Creating the Python virtual environment (.venv)..."
    run_logged venv "$PYTHON" -m venv .venv
  fi
  local wanted
  wanted="$(content_hash pyproject.toml)"
  if [[ "$(cat .venv/.packages-hash 2> /dev/null || true)" == "$wanted" ]]; then
    log_info "Python packages are up to date"
    return 0
  fi
  log_info "Installing Python packages (CPU-only PyTorch keeps the download small)..."
  retry_logged 3 pip .venv/bin/python -m pip install --disable-pip-version-check --progress-bar off \
    --extra-index-url https://download.pytorch.org/whl/cpu torch
  retry_logged 3 pip .venv/bin/python -m pip install --disable-pip-version-check --progress-bar off -e .
  echo "$wanted" > .venv/.packages-hash
}

install_frontend_packages() {
  [[ -f frontend/package.json ]] || fatal "frontend/package.json is missing; the repository looks incomplete"
  local wanted
  wanted="$(content_hash frontend/package.json frontend/package-lock.json)"
  if [[ -d frontend/node_modules && "$(cat frontend/node_modules/.packages-hash 2> /dev/null || true)" == "$wanted" ]]; then
    log_info "Frontend packages are up to date"
    return 0
  fi
  log_info "Installing frontend packages (npm ci)..."
  retry_logged 3 npm bash -c 'cd frontend && npm ci --no-audit --no-fund'
  echo "$wanted" > frontend/node_modules/.packages-hash
}

validate_config_in_python() { # the application's own validation covers every rule the shell checks cannot
  local output status=0 line
  output="$(.venv/bin/python -m app.core.config 2>&1)" || status=$?
  if (( status != 0 )); then
    while IFS= read -r line; do emit ERROR config "$line"; done <<< "$output"
    fatal "The application rejected config.env (details above). Fix it and run ./start.sh again."
  fi
  emit INFO config "$output"
}

# ---------------------------------------------------------------- step 3: models and Ollama
download_models() {
  [[ "${BOOTSTRAP_DOWNLOAD_HF_MODELS:-true}" == true ]] || { log_info "Model download disabled (BOOTSTRAP_DOWNLOAD_HF_MODELS=false)"; return 0; }
  if .venv/bin/python scripts/download_models.py --check > /dev/null 2>&1; then
    log_info "Hugging Face models are already cached"
    return 0
  fi
  log_info "Downloading Hugging Face models (one-time, needs internet)..."
  run_app_command models .venv/bin/python scripts/download_models.py
}

ollama_is_up() { curl -fsS -m 2 "${OLLAMA_BASE_URL:-http://127.0.0.1:11434}/api/tags" > /dev/null 2>&1; }

ensure_ollama_model() { # model, auto-pull flag
  local model="$1" auto_pull="$2" models
  if ! models="$(OLLAMA_HOST="$OLLAMA_BASE_URL" ollama list 2>&1)"; then
    log_warn "Could not list models on the configured Ollama server; check its availability."
    return 1
  fi
  if awk -v target="$model" '
    BEGIN { if (index(target, ":") == 0) target = target ":latest" }
    NR > 1 {
      name = $1
      if (index(name, ":") == 0) name = name ":latest"
      if (name == target) found = 1
    }
    END { exit !found }
  ' <<< "$models"; then
    log_info "Ollama model '$model' is installed"
  elif [[ "$auto_pull" == true ]]; then
    log_info "Pulling Ollama model '$model' (large download, needs internet)..."
    OLLAMA_HOST="$OLLAMA_BASE_URL" run_logged ollama ollama pull "$model"
  else
    log_warn "Ollama model '$model' is not installed; pull it on the configured server if needed."
  fi
}

ensure_ollama() {
  local vision_model="${OLLAMA_VISION_MODEL-qwen3-vl:32b}"
  [[ "${OLLAMA_ENABLED:-true}" == true ]] || { log_info "Ollama is disabled (OLLAMA_ENABLED=false); search works, answers are unavailable"; return 0; }
  if ! command -v ollama > /dev/null 2>&1; then
    log_warn "Ollama is not installed, so questions cannot be answered (search still works). Install it from https://ollama.com or set OLLAMA_ENABLED=false."
    return 0
  fi
  if ! ollama_is_up; then
    [[ "${START_OLLAMA_IF_INSTALLED:-true}" == true && ( "$OLLAMA_BASE_URL" == http://127.0.0.1:* || "$OLLAMA_BASE_URL" == http://localhost:* ) ]] \
      || { log_warn "Ollama is not reachable at the configured endpoint; answers will be unavailable until it runs"; return 0; }
    (( SETUP_ONLY == 1 )) && return 0
    log_info "Starting Ollama..."
    ollama serve > >(log_stream ollama) 2>&1 &
    CHILD_PIDS+=("$!")
    echo "$!" > "$RUN_DIR/ollama.pid"
    local attempt
    for attempt in $(seq 1 60); do ollama_is_up && break; sleep 0.5; done
    ollama_is_up || fatal "Ollama was started but did not answer at the configured endpoint within 30 seconds"
  fi
  log_info "Ollama is running at the configured endpoint"
  ensure_ollama_model "$OLLAMA_MODEL" "${OLLAMA_AUTO_PULL:-false}" || return 0
  if [[ -n "$vision_model" ]]; then
    if [[ "$OLLAMA_BASE_URL" =~ ^https?://(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?/?$ ]]; then
      ensure_ollama_model "$vision_model" "${OLLAMA_AUTO_PULL_VISION:-false}" || return 0
    else
      log_warn "Image descriptions require a loopback Ollama URL; vision model will not be pulled."
    fi
  fi
}

# ---------------------------------------------------------------- step 4 and 5: database, build
prepare_database() {
  log_info "Preparing the database..."
  run_app_command database .venv/bin/python -m app.database.migrate
}

build_frontend() {
  [[ "$APP_ENV" == production ]] || return 0
  local wanted
  wanted="$(find frontend/src frontend/index.html frontend/vite.config.ts frontend/tsconfig.json frontend/package.json -type f -print0 | sort -z | xargs -0 cat | { sha256sum 2> /dev/null || shasum -a 256; } | cut -d' ' -f1)-$API_PREFIX"
  if [[ -f frontend/dist/.build-hash && "$(cat frontend/dist/.build-hash)" == "$wanted" ]]; then
    log_info "The web UI build is up to date"
    return 0
  fi
  log_info "Building the web UI (production)..."
  run_logged web bash -c 'cd frontend && npm run build'
  echo "$wanted" > frontend/dist/.build-hash
}

# ---------------------------------------------------------------- step 6: launch
port_is_free() { # port_is_free HOST PORT
  "$ROOT/.venv/bin/python" - "$1" "$2" <<'PY'
import socket, sys
host, port = sys.argv[1], int(sys.argv[2])
probe = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # like real servers: ignore TIME_WAIT leftovers
try:
    probe.bind((host, port))
except OSError:
    sys.exit(1)
finally:
    probe.close()
PY
}

check_port() {
  local host="$1" port="$2" name="$3" variable="$4" owner
  if ! port_is_free "$host" "$port"; then
    owner="$( (command -v ss > /dev/null && ss -ltnp "sport = :$port" 2> /dev/null | tail -n +2 | head -1) || true)"
    fatal "$name port $port on $host is already in use. Change $variable in config.env or stop the other program. ${owner:+Owner: $owner}"
  fi
}

check_ports() {
  check_port "$APP_HOST" "$APP_PORT" "API" "APP_PORT"
  check_port "$FRONTEND_HOST" "$FRONTEND_PORT" "Web UI" "FRONTEND_PORT"
}

connection_host() {
  case "$1" in
    0.0.0.0) printf '127.0.0.1' ;;
    ::) printf '[::1]' ;;
    *:*) printf '[%s]' "$1" ;;
    *) printf '%s' "$1" ;;
  esac
}

wait_until_ready() { # wait_until_ready URL NAME PID TIMEOUT_SECONDS
  local url="$1" name="$2" pid="$3" limit="$4" waited=0
  until curl --noproxy '*' -fsS -m 2 "$url" > /dev/null 2>&1; do
    kill -0 "$pid" 2> /dev/null || fatal "$name exited during start-up; see the log above and $LOG_PATH"
    waited=$((waited + 1))
    (( waited > limit * 2 )) && fatal "$name did not become ready within ${limit}s at $url; see $LOG_PATH"
    sleep 0.5
  done
}

launch_services() {
  local api_url="http://$(connection_host "$APP_HOST"):$APP_PORT"
  local web_url="http://$(connection_host "$FRONTEND_HOST"):$FRONTEND_PORT"
  local web_command=(node_modules/.bin/vite)
  [[ "$APP_ENV" == production ]] && web_command=(node_modules/.bin/vite preview)
  export APP_HOST APP_PORT FRONTEND_HOST FRONTEND_PORT API_PREFIX

  log_info "Starting the API on $api_url ..."
  .venv/bin/python -m uvicorn app.main:create_app --factory --app-dir backend \
    --host "$APP_HOST" --port "$APP_PORT" --workers 1 --log-level warning --no-access-log \
    > >(forward_app_output api) 2>&1 &
  CHILD_PIDS+=("$!")
  echo "$!" > "$RUN_DIR/api.pid"
  local api_pid="$!"

  log_info "Starting the web UI on http://$FRONTEND_HOST:$FRONTEND_PORT ($APP_ENV) ..."
  (cd frontend && exec "${web_command[@]}" --strictPort) > >(log_stream web) 2>&1 &
  CHILD_PIDS+=("$!")
  echo "$!" > "$RUN_DIR/web.pid"
  local web_pid="$!"

  wait_until_ready "$api_url$API_PREFIX/health" "The API" "$api_pid" 120
  wait_until_ready "$web_url/" "The web UI" "$web_pid" 60

  log_info "LifeVault is running: web UI $web_url | API $api_url$API_PREFIX | API docs $api_url/docs"
  log_info "Log file: $LOG_PATH. Press Ctrl+C or run ./stop.sh to stop everything."

  # Stay in the foreground; when any managed service dies, stop the rest and report which one.
  local status=0 service pid stopped=()
  suspend_error_handling
  wait -n "${CHILD_PIDS[@]}" 2> /dev/null
  status=$?
  resume_error_handling
  for service in api web ollama; do
    [[ -f "$RUN_DIR/$service.pid" ]] || continue
    pid="$(cat "$RUN_DIR/$service.pid")"
    kill -0 "$pid" 2> /dev/null || stopped+=("$service (PID $pid)")
  done
  fatal "Service stopped unexpectedly: ${stopped[*]:-unknown} (exit status $status). Stopping the others; see the log above."
}

main() {
  parse_arguments "$@"
  if [[ ! -e "$CONFIG_FILE" && ! -L "$CONFIG_FILE" ]]; then
    [[ -r "$ROOT/config.env.example" ]] || fatal "Cannot initialize config.env: config.env.example is missing or unreadable."
    (umask 077; set -o noclobber; cat "$ROOT/config.env.example" > "$CONFIG_FILE") ||
      fatal "Cannot create config.env from config.env.example. Check the project directory permissions."
    log_info "Created config.env from config.env.example. Review it to change the defaults."
  fi
  load_config
  [[ -n "$LOG_PATH" ]] || fatal "Cannot initialize the setup log. Check LOG_DIR permissions in config.env."
  log_info "Starting LifeVault from $ROOT (log file: $LOG_PATH)"
  validate_config
  trap 'log_info "Stop requested"; exit 0' INT TERM
  trap cleanup EXIT
  export HF_HUB_DISABLE_PROGRESS_BARS=1 PYTHONUNBUFFERED=1
  check_platform
  acquire_lock
  if (( RESET == 1 )); then
    reset_vault
    exit 0
  fi
  select_restore_zip
  mkdir -p "$TOOLS_DIR"

  ensure_python
  ensure_node
  ensure_ocr
  install_python_packages
  install_frontend_packages
  validate_config_in_python
  if (( SETUP_ONLY == 0 )); then check_ports; fi
  download_models
  if (( RESTORE == 1 )); then
    check_ports
    LIFEVAULT_RESTORE_PARENT="$$" bash "$ROOT/scripts/restore.sh" --zip "$RESTORE_ZIP"
  fi
  ensure_ollama
  prepare_database
  build_frontend
  if (( SETUP_ONLY == 1 )); then
    log_info "Setup complete (--setup-only): nothing was started"
    exit 0
  fi
  check_ports
  launch_services
}

main "$@"
