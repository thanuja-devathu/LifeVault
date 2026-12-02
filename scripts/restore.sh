#!/usr/bin/env bash
# Restore a backup made by scripts/backup.sh. Stop LifeVault first. The current data is moved
# aside (DATA_DIR/restore-previous-<timestamp>), never deleted.
# Usage: scripts/restore.sh <backup-dir> | scripts/restore.sh --zip <backup.zip>
SCRIPT_COMPONENT="restore.sh"
# shellcheck source=scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
load_config

backup_dir="${1:-}"
data_dir="$(resolve_path "${DATA_DIR:-./data}")"
database_file="${DATABASE_URL:-sqlite:///./data/lifevault.db}"
database_file="$(resolve_path "${database_file#sqlite:///}")"
upload_dir="$(resolve_path "${UPLOAD_DIR:-./data/uploads}")"
index_dir="$(resolve_path "${FAISS_DIR:-./data/index}")"

lock_file="$data_dir/run/start.lock"
if [[ -f "$lock_file" ]]; then
  owner="$(cat "$lock_file")"
  if [[ "$owner" =~ ^[1-9][0-9]*$ ]] && kill -0 "$owner" 2> /dev/null; then
    [[ "${LIFEVAULT_RESTORE_PARENT:-}" == "$owner" && "$PPID" == "$owner" ]] ||
      fatal "LifeVault is running. Run ./stop.sh first."
  fi
fi

if [[ "$backup_dir" == --zip ]]; then
  [[ "$#" == 2 && -f "$2" ]] || fatal "Usage: scripts/restore.sh --zip <backup.zip>"
  mkdir -p "$data_dir"
  backup_dir="$(mktemp -d "$data_dir/.restore-staging.XXXXXX")"
  trap 'rm -rf -- "$backup_dir"' EXIT
  run_logged restore-zip "$ROOT/.venv/bin/python" "$ROOT/scripts/unpack_backup.py" "$2" "$backup_dir"
fi

[[ -n "$backup_dir" && -f "$backup_dir/lifevault.db" && -d "$backup_dir/uploads" && -d "$backup_dir/index" ]] ||
  fatal "Backup must contain lifevault.db, uploads/, and index/."
mkdir -p "$data_dir" "$(dirname "$database_file")" "$(dirname "$upload_dir")" "$(dirname "$index_dir")"
previous_dir="$(mktemp -d "$data_dir/restore-previous-$(date +%Y%m%d-%H%M%S).XXXXXX")"
log_info "Keeping previous data in $previous_dir"
for stored in "$database_file" "$database_file-wal" "$database_file-shm" "$upload_dir" "$index_dir"; do
  [[ -e "$stored" ]] && mv "$stored" "$previous_dir/"
done
cp -a "$backup_dir/lifevault.db" "$database_file"
cp -a "$backup_dir/uploads" "$upload_dir"
cp -a "$backup_dir/index" "$index_dir"
log_info "Restored from ${2:-$backup_dir}; the previous data is kept in $previous_dir"
log_info "Next: .venv/bin/python scripts/rebuild_index.py --repair   (verifies FAISS against SQLite)"
