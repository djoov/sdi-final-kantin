#!/usr/bin/env bash
# Backup konsisten database environment ke $KANTIN_HOME/<env>/backups (+ SHA-256 dan statistik record).
#   scripts/backup.sh <staging|production>
source "$(dirname "$0")/lib.sh"
[[ $# -eq 1 ]] || die "pemakaian: backup.sh <env>"
load_env "$1"
RELEASE="$(current_release)"
FILE="$STATE/backups/kantin-$ENV_NAME-$(date -u +%Y%m%dT%H%M%SZ).db"
compose "$RELEASE" exec -T app python -m app.backup dump > "$FILE"
head -c 16 "$FILE" | grep -q "SQLite format 3" || die "backup tidak valid: $FILE"
( cd "$(dirname "$FILE")" && sha256sum "$(basename "$FILE")" > "$(basename "$FILE").sha256" )
compose "$RELEASE" exec -T app python -m app.backup stats > "$FILE.stats.json"
log "backup: $FILE ($(stat -c %s "$FILE") byte)"
cat "$FILE.sha256" "$FILE.stats.json"
