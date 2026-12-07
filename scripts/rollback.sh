#!/usr/bin/env bash
# Rollback versi: deploy ulang image + konfigurasi rilis SEBELUMNYA (previous.env) lewat deploy.sh,
# sehingga tetap ada smoke test dan pencatatan downtime. Restart image yang sama BUKAN rollback.
#   scripts/rollback.sh <staging|production>
source "$(dirname "$0")/lib.sh"
[[ $# -eq 1 ]] || die "pemakaian: rollback.sh <env>"
load_env "$1"
[[ -f "$STATE/previous.env" ]] || die "tidak ada rilis sebelumnya di $ENV_NAME"
PREV_IMAGE="$(sed -n 's/^IMAGE=//p' "$STATE/previous.env")"
PREV_FAULT="$(sed -n 's/^FAULT_MODE=//p' "$STATE/previous.env")"
CUR_IMAGE="$(sed -n 's/^IMAGE=//p' "$STATE/current.env")"
[[ "$PREV_IMAGE" != "$CUR_IMAGE" || "$PREV_FAULT" != "$(sed -n 's/^FAULT_MODE=//p' "$STATE/current.env")" ]] \
  || die "rilis sebelumnya identik dengan rilis aktif; itu restart, bukan rollback"
log "ROLLBACK $ENV_NAME: $CUR_IMAGE -> $PREV_IMAGE (fault=${PREV_FAULT:-normal})"
exec bash "$ROOT/scripts/deploy.sh" "$ENV_NAME" "$PREV_IMAGE" --fault "${PREV_FAULT:-normal}"
