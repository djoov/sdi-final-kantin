#!/usr/bin/env bash
# Deploy image berdigest ke staging/production, ukur downtime, smoke test, rollback otomatis bila gagal.
#   scripts/deploy.sh <staging|production> <registry/nama@sha256:...> [--fault normal|error|slow]
# Strategi: recreate (container lama dihentikan lalu diganti) dengan downtime terukur.
source "$(dirname "$0")/lib.sh"

[[ $# -ge 2 ]] || die "pemakaian: deploy.sh <env> <image@sha256:digest> [--fault MODE]"
load_env "$1"
IMAGE_REF="$2"; shift 2
FAULT_MODE=normal
AUTO_ROLLBACK=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --fault) FAULT_MODE="$2"; shift 2 ;;
    --no-auto-rollback) AUTO_ROLLBACK=0; shift ;;   # khusus drill: biarkan rilis rusak hidup untuk diagnosis
    *) die "opsi tidak dikenal: $1" ;;
  esac
done
[[ "$IMAGE_REF" =~ @sha256:[0-9a-f]{64}$ ]] || die "image harus direferensikan dengan digest (…@sha256:…)"
if [[ "$ENV_NAME" == production ]]; then
  [[ "$FAULT_MODE" == normal ]] || die "fault terkontrol tidak boleh di production"
  [[ "$AUTO_ROLLBACK" == 1 ]] || die "--no-auto-rollback tidak boleh di production"
fi

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUN="$STATE/releases/$STAMP"
mkdir -p "$RUN"
CANDIDATE="$RUN/release.env"
printf 'IMAGE=%s\nFAULT_MODE=%s\n' "$IMAGE_REF" "$FAULT_MODE" > "$CANDIDATE"

log "pull $IMAGE_REF"
docker pull --quiet "$IMAGE_REF" >/dev/null
VERSION="$(image_label "$IMAGE_REF" org.opencontainers.image.version)"
COMMIT="$(image_label "$IMAGE_REF" org.opencontainers.image.revision)"
log "kandidat versi=$VERSION commit=$COMMIT fault=$FAULT_MODE env=$ENV_NAME port=$HOST_PORT"

URL="http://127.0.0.1:$HOST_PORT"
python3 "$ROOT/scripts/probe.py" --url "$URL/health" --out "$RUN/downtime.json" &
PROBE=$!
sleep 1

T0=$(date +%s.%N)
compose "$CANDIDATE" up -d --wait --wait-timeout 90 2>&1 | tee "$RUN/compose-up.log" || true
T1=$(date +%s.%N)
sleep 1
kill -TERM "$PROBE"; wait "$PROBE" || true

SMOKE_ARGS=(--url "$URL" --expect-version "$VERSION" --expect-commit "$COMMIT")
if python3 "$ROOT/scripts/smoke.py" "${SMOKE_ARGS[@]}" > "$RUN/smoke.json"; then
  [[ -f "$STATE/current.env" ]] && cp "$STATE/current.env" "$STATE/previous.env"
  cp "$CANDIDATE" "$STATE/current.env"
  RESULT=success
elif [[ "$AUTO_ROLLBACK" == 0 ]]; then
  # Drill: rilis rusak tetap aktif; rollback.sh nanti kembali ke previous (= rilis baik terakhir).
  [[ -f "$STATE/current.env" ]] && cp "$STATE/current.env" "$STATE/previous.env"
  cp "$CANDIDATE" "$STATE/current.env"
  RESULT=failed-kept
else
  RESULT=failed
fi

python3 - "$RUN" "$ENV_NAME" "$IMAGE_REF" "$VERSION" "$COMMIT" "$FAULT_MODE" "$RESULT" "$T0" "$T1" <<'PY' | tee -a "$STATE/history.jsonl"
import json, sys
run, env, image, version, commit, fault, result, t0, t1 = sys.argv[1:]
down = json.load(open(run + "/downtime.json"))
print(json.dumps({"release": run.rsplit("/", 1)[-1], "env": env, "image": image, "version": version,
                  "commit": commit, "fault_mode": fault, "result": result,
                  "compose_up_s": round(float(t1) - float(t0), 2),
                  "downtime_ms": down["longest_outage_ms"], "failed_probes": down["failed_probes"]}))
PY

if [[ "$RESULT" == success ]]; then
  log "DEPLOY BERHASIL: $ENV_NAME = v$VERSION ($IMAGE_REF)"
  exit 0
fi

log "SMOKE TEST GAGAL — detail: $RUN/smoke.json"
if [[ "$RESULT" == failed-kept ]]; then
  log "DRILL: rilis gagal DIBIARKAN aktif (--no-auto-rollback). Pulihkan dengan: bash scripts/rollback.sh $ENV_NAME"
elif [[ -f "$STATE/current.env" ]]; then
  log "ROLLBACK otomatis ke rilis terakhir yang baik: $(grep '^IMAGE=' "$STATE/current.env")"
  compose "$STATE/current.env" up -d --wait --wait-timeout 90
  GOOD_IMAGE="$(sed -n 's/^IMAGE=//p' "$STATE/current.env")"
  python3 "$ROOT/scripts/smoke.py" --url "$URL" \
    --expect-version "$(image_label "$GOOD_IMAGE" org.opencontainers.image.version)" > "$RUN/smoke-after-rollback.json" \
    && log "rollback terverifikasi (transaksi ulang lolos)" || log "PERINGATAN: smoke setelah rollback juga gagal"
fi
exit 1
