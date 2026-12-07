"""Konfigurasi dibaca dari environment / file secret (12-factor). Tidak ada nilai rahasia di source."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAULT_MODES = {"normal", "error", "slow"}


def _read_version():
    try:
        return (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "dev"


def _read_secret(path):
    if not path:
        return None
    value = Path(path).read_text(encoding="utf-8").strip()
    if len(value) < 32:
        raise ValueError("secret key terlalu pendek (minimal 32 karakter)")
    return value


def _float(name, default):
    return float(os.environ.get(name, default))


def load_config(overrides=None):
    env = os.environ
    cfg = {
        "APP_ENV": env.get("APP_ENV", "local"),
        "APP_VERSION": env.get("APP_VERSION") or _read_version(),
        "GIT_COMMIT": env.get("GIT_COMMIT", "unknown"),
        "BUILD_TIME": env.get("BUILD_TIME", "unknown"),
        "DATABASE_PATH": env.get("DATABASE_PATH", str(ROOT / "data" / "kantin.db")),
        "SECRET_KEY_FILE": env.get("SECRET_KEY_FILE", ""),
        "FAULT_MODE": env.get("FAULT_MODE", "normal"),
        "SLOW_DELAY_SECONDS": _float("SLOW_DELAY_SECONDS", 0.4),
        "METRICS_WINDOW": int(env.get("METRICS_WINDOW", 50)),
        "METRICS_MIN_SAMPLES": int(env.get("METRICS_MIN_SAMPLES", 20)),
        "METRICS_STALE_SECONDS": _float("METRICS_STALE_SECONDS", 60),
        "ALERT_ERROR_THRESHOLD": _float("ALERT_ERROR_THRESHOLD", 0.05),
        "ALERT_LATENCY_MS": _float("ALERT_LATENCY_MS", 300),
    }
    cfg.update(overrides or {})
    if cfg["FAULT_MODE"] not in FAULT_MODES:
        raise ValueError("FAULT_MODE harus salah satu dari " + ", ".join(sorted(FAULT_MODES)))
    if cfg["APP_ENV"] == "production" and cfg["FAULT_MODE"] != "normal":
        raise ValueError("fault terkontrol hanya boleh di staging/salinan uji, bukan production")
    secret = cfg.get("SECRET_KEY") or _read_secret(cfg["SECRET_KEY_FILE"])
    if not secret:
        if cfg["APP_ENV"] in {"staging", "production"}:
            raise ValueError("SECRET_KEY_FILE wajib di staging/production")
        secret = "local-dev-only-secret-not-for-deployment-000"
    cfg["SECRET_KEY"] = secret
    return cfg
