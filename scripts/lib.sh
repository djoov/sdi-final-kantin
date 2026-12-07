# shellcheck shell=bash
# Fungsi bersama untuk skrip deployment. Di-source, bukan dijalankan langsung.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KANTIN_HOME="${KANTIN_HOME:-$HOME/kantin-deploy}"

die() { echo "ERROR: $*" >&2; exit 1; }
log() { echo "[$(date -u +%FT%TZ)] $*"; }

load_env() {
  ENV_NAME="$1"
  case "$ENV_NAME" in staging|production) ;; *) die "environment harus staging atau production" ;; esac
  # shellcheck disable=SC1090
  set -a; source "$ROOT/deploy/$ENV_NAME.env"; set +a
  STATE="$KANTIN_HOME/$ENV_NAME"
  mkdir -p "$STATE/releases" "$STATE/backups"
  chmod 700 "$KANTIN_HOME" "$STATE"
  SECRET_FILE="$STATE/secret_key.txt"
  if [[ ! -s "$SECRET_FILE" ]]; then
    ( umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(48))' > "$SECRET_FILE" )
    chmod 444 "$SECRET_FILE"
    log "secret baru dibuat untuk $ENV_NAME (nilai tidak ditampilkan)"
  fi
  export SECRET_FILE
}

# compose <release-file> <args...>
compose() {
  local release="$1"; shift
  docker compose --project-directory "$ROOT" -f "$ROOT/compose.yaml" \
    --env-file "$ROOT/deploy/$ENV_NAME.env" --env-file "$release" "$@"
}

current_release() { [[ -f "$STATE/current.env" ]] && echo "$STATE/current.env" || die "belum ada rilis aktif di $ENV_NAME"; }

image_label() { docker image inspect --format "{{ index .Config.Labels \"$2\" }}" "$1"; }
