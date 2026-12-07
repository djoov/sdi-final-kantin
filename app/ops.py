"""Endpoint operasional. Tidak masuk metrics transaksi bisnis."""
import sqlite3

from flask import Blueprint, current_app, g, jsonify, render_template

from . import db

bp = Blueprint("ops", __name__)


@bp.get("/health")
def health():
    """Liveness: proses dapat merespons. Tidak memeriksa database."""
    return jsonify({"status": "up", "request_id": g.request_id})


@bp.get("/ready")
def ready():
    """Readiness: database dapat dibuka dan di-query."""
    try:
        ok = db.ping()
    except sqlite3.Error as error:
        return jsonify({"status": "not_ready", "database": "error: " + type(error).__name__,
                        "request_id": g.request_id}), 503
    return jsonify({"status": "ready" if ok else "not_ready", "database": "ok" if ok else "error",
                    "request_id": g.request_id}), 200 if ok else 503


@bp.get("/version")
def version():
    cfg = current_app.config
    return jsonify({"service": "kantin", "version": cfg["APP_VERSION"], "commit": cfg["GIT_COMMIT"],
                    "build_time": cfg["BUILD_TIME"], "environment": cfg["APP_ENV"],
                    "fault_mode": cfg["FAULT_MODE"], "request_id": g.request_id})


@bp.get("/metrics.json")
def metrics():
    return jsonify(current_app.extensions["kantin_metrics"].snapshot())


@bp.get("/dashboard")
def dashboard():
    return render_template("dashboard.html")
