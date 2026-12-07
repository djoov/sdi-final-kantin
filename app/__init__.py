"""App factory aplikasi pemesanan kantin (Final Project SDI, Kelompok 1)."""
import time

from flask import Flask, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from . import bisnis, db, ops, telemetry
from .config import load_config
from .telemetry import Metrics, Span, emit


def create_app(overrides=None):
    cfg = load_config(overrides)
    app = Flask(__name__)
    app.config.update(cfg)
    telemetry.configure(cfg["APP_ENV"], cfg["APP_VERSION"])
    app.extensions["kantin_metrics"] = Metrics(
        cfg["METRICS_WINDOW"], cfg["METRICS_MIN_SAMPLES"], cfg["METRICS_STALE_SECONDS"],
        cfg["ALERT_ERROR_THRESHOLD"], cfg["ALERT_LATENCY_MS"])
    db.init_db(cfg["DATABASE_PATH"])
    app.register_blueprint(bisnis.bp)
    app.register_blueprint(ops.bp)
    app.teardown_appcontext(db.close_db)
    _register_hooks(app)
    emit({"level": "INFO", "event": "startup", "commit": cfg["GIT_COMMIT"], "fault_mode": cfg["FAULT_MODE"]})
    return app


def _wants_json():
    return request.path.startswith("/api/") or request.blueprint == "ops"


def _register_hooks(app):
    @app.before_request
    def _start():
        g.request_id = telemetry.request_id_from(request.headers.get("X-Request-ID"))
        g.started = time.perf_counter()
        g.root_span = Span("http.request", "server").__enter__()
        if request.blueprint != "bisnis":
            return None
        mode = app.config["FAULT_MODE"]
        if mode == "slow":
            with Span("fault.slow_simulated"):
                time.sleep(app.config["SLOW_DELAY_SECONDS"])
        elif mode == "error":
            message = "SIMULASI fault terkontrol: layanan bisnis tidak tersedia"
            if _wants_json():
                return jsonify({"error": message, "simulasi": True, "request_id": g.request_id}), 503
            return render_template("error.html", code=503, message=message), 503
        return None

    @app.after_request
    def _finish(response):
        duration_ms = (time.perf_counter() - g.started) * 1000
        root = g.pop("root_span", None)
        if root is not None:
            if response.status_code >= 500:
                root.status = "ERROR"
            root.__exit__(None, None, None)
        response.headers["X-Request-ID"] = g.request_id
        rule = request.url_rule.rule if request.url_rule else "<unmatched>"
        emit({"level": "ERROR" if response.status_code >= 500 else "INFO", "event": "request",
              "request_id": g.request_id, "span_id": root.span_id if root else None,
              "method": request.method, "route": rule, "status": response.status_code,
              "duration_ms": round(duration_ms, 3)})
        if request.blueprint == "bisnis" and request.url_rule is not None:
            app.extensions["kantin_metrics"].record(response.status_code, duration_ms, g.request_id)
        return response

    @app.errorhandler(Exception)
    def _error(err):
        if isinstance(err, HTTPException):
            code, message = err.code, err.description
        else:
            code, message = 500, "kesalahan internal"
            emit({"level": "ERROR", "event": "exception", "request_id": g.get("request_id"),
                  "error_type": type(err).__name__})
        if _wants_json() or not request.accept_mimetypes.accept_html:
            return jsonify({"error": message, "request_id": g.get("request_id")}), code
        return render_template("error.html", code=code, message=message), code
