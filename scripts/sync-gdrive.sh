#!/usr/bin/env bash
# sync-gdrive.sh — Mirror the shared Google Drive "Recettes" folder into data/.
#
# Source of truth:   shared-with-me folder  gdrive:Recettes
# Local target:      data/Recettes
#
# Setup (one-time):
#   brew install rclone
#   rclone authorize "drive"                      # browser OAuth, then:
#   rclone config create gdrive drive token '<paste token>'
#
# Usage:
#   scripts/sync-gdrive.sh             mirror sync (adds, updates AND deletes)
#   scripts/sync-gdrive.sh --dry-run   preview deletions/copies first
#
# Safety:
#   - deleted/overwritten local files are moved to .build/gdrive-removed/<date>/
#     (not destroyed), committed by --backup-dir
#   - "Photo livre de Recettes" (raw album photos) and "Questions ?.docx"
#     (scratch doc) stay un-synced by design — see the exclude list below

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REMOTE="gdrive:Recettes"
DEST="$ROOT/data/Recettes"
BACKUP="$ROOT/.build/gdrive-removed/$(date +%Y-%m-%d)"

mkdir -p "$BACKUP"

echo "Syncing $REMOTE -> data/Recettes/"
echo "(deletions backed up to .build/gdrive-removed/$(date +%Y-%m-%d)/)"
echo

rclone sync "$REMOTE" "$DEST" \
  --drive-shared-with-me \
  --drive-export-formats docx \
  --backup-dir "$BACKUP" \
  --exclude "Photo livre de Recettes/" \
  --exclude "Questions ?.docx" \
  "$@"

echo
echo "Done. Removed/overwritten files are in: $BACKUP"
