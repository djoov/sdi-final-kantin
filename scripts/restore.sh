#!/usr/bin/env bash
# Restore file backup ke database environment (verifikasi SHA-256 + integrity_check di dalam container).
#   scripts/restore.sh <staging|production> <file.db> [--yes-production]
source "$(dirname "$0")/lib.sh"
[[ $# -ge 2 ]] || die "pemakaian: restore.sh <env> <file.db> [--yes-production]"
load_env "$1"
FILE="$2"
[[ -f "$FILE" ]] || die "file tidak ada: $FILE"
if [[ "$ENV_NAME" == production && "${3:-}" != --yes-production ]]; then
  die "restore production butuh --yes-production (latihan restore dilakukan di staging)"
fi
if [[ -f "$FILE.sha256" ]]; then
  ( cd "$(dirname "$FILE")" && sha256sum -c "$(basename "$FILE").sha256" ) || die "checksum backup tidak cocok"
fi
RELEASE="$(current_release)"
log "sebelum restore:"; compose "$RELEASE" exec -T app python -m app.backup stats
compose "$RELEASE" exec -T app python -m app.backup load < "$FILE"
log "restore selesai dari $FILE; verifikasi transaksi:"
python3 "$ROOT/scripts/smoke.py" --url "http://127.0.0.1:$HOST_PORT" > /dev/null || die "smoke setelah restore gagal"
log "smoke lolos"
