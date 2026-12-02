#!/usr/bin/env bash
# Consistent backup: SQLite backup API (safe while running) + uploads + FAISS index.
# Usage: scripts/backup.sh [destination-dir]   (default: DATA_DIR/backups/<timestamp>)
SCRIPT_COMPONENT="backup.sh"
# shellcheck source=scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
load_config

data_dir="$(resolve_path "${DATA_DIR:-./data}")"
database_file="${DATABASE_URL:-sqlite:///./data/lifevault.db}"
database_file="$(resolve_path "${database_file#sqlite:///}")"
[[ -f "$database_file" ]] || fatal "No database found at $database_file (DATABASE_URL in config.env)"
destination="${1:-$data_dir/backups/$(date +%Y%m%d-%H%M%S)}"
mkdir -p "$destination" || fatal "Cannot create the backup folder $destination"
[[ ! -L "$destination" && -d "$destination" ]] || fatal "Backup destination must be a directory, not a symbolic link: $destination"
first_entry="$(find "$destination" -mindepth 1 -maxdepth 1 -print -quit)" \
  || fatal "Cannot inspect backup destination: $destination"
[[ -z "$first_entry" ]] \
  || fatal "Backup destination is not empty: $destination. Choose a new or empty directory."

"$ROOT/.venv/bin/python" - "$database_file" "$destination/lifevault.db" <<'PY' || fatal "SQLite backup of $database_file failed"
import sqlite3, sys
source = sqlite3.connect(sys.argv[1])
target = sqlite3.connect(sys.argv[2])
with target:
    source.backup(target)
source.close()
target.close()
PY
copy_storage_directory() {
  local source="$1" target="$2"
  if [[ -d "$source" ]]; then
    try_logged backup cp -a "$source" "$target" || fatal "Cannot copy $source to $target; the backup is incomplete."
  elif [[ -e "$source" || -L "$source" ]]; then
    fatal "Cannot back up $source: it is not a directory."
  else
    mkdir -p "$target" || fatal "Cannot create empty backup directory $target."
  fi
}

copy_storage_directory "$(resolve_path "${UPLOAD_DIR:-./data/uploads}")" "$destination/uploads"
copy_storage_directory "$(resolve_path "${FAISS_DIR:-./data/index}")" "$destination/index"
log_info "Backup written to $destination"
log_info "For a perfectly consistent set, pause uploads and indexing first (./stop.sh)"
