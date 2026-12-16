#!/bin/bash
# Weekly backup: pull new and changed rows from Supabase, then copy the folder to private cloud storage.
# The secret key is read from the macOS Keychain (add it once, see docs/problem_reports.md "Weekly backup").
# Uploads to the accessibility_map_data folder in the team Google Drive (ID below) through the rclone "drive" remote.
# Override with ATLAS_BACKUP_REMOTE (any rclone remote:folder); set it to "none" for a local-only run.
set -euo pipefail
cd "$(dirname "$0")/.."
export SUPABASE_SERVICE_KEY="$(security find-generic-password -s atlas-supabase-service -w)"
OUT=data/private/backups/supabase
.venv/bin/python scripts/backup_supabase.py --out "$OUT"
DRIVE_ID=0AA-sN2N-9_QFUk9PVA
REMOTE="${ATLAS_BACKUP_REMOTE:-drive,team_drive=$DRIVE_ID,root_folder_id=:accessibility_map_data}"
if [ "$REMOTE" != "none" ]; then
  rclone copy "$OUT" "$REMOTE" --update --exclude "state.json"
  echo "copied to $REMOTE"
else
  echo "ATLAS_BACKUP_REMOTE=none: nothing uploaded"
fi
