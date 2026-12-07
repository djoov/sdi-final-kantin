"""Log JSON, span sederhana di dalam satu aplikasi, dan metrics window.

Ini tracing di dalam SATU proses (request -> operasi database), bukan tracing terdistribusi.
Log memakai allowlist: tidak menyimpan query string, body, nama pemesan, header, atau secret.
"""
from collections import deque
from datetime import datetime, timezone
import json
import math
import re
import secrets
import sys
import threading
import time

from flask import g, has_request_context

SERVICE = "kantin"
_write_lock = threading.Lock()
_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{8,64}")
_context = {"env": "local", "version": "dev"}


def configure(env, version):
    _context.update(env=env, version=version)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def emit(record):
    line = json.dumps({"timestamp": now_iso(), "service": SERVICE, **_context, **record}, ensure_ascii=False)
    with _write_lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def request_id_from(header):
    return header if header and _REQUEST_ID.fullmatch(header) else secrets.token_hex(16)


class Span:
    """Span bersarang memakai stack di flask.g; parent = span yang sedang aktif."""

    def __init__(self, name, kind="internal"):
        self.name, self.kind, self.status = name, kind, "OK"
        self.span_id = secrets.token_hex(8)
        self.parent = None
        self.duration_ms = 0.0

    def __enter__(self):
        if has_request_context():
            stack = g.setdefault("span_stack", [])
            self.parent = stack[-1].span_id if stack else None
            stack.append(self)
        self._start = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.duration_ms = (time.perf_counter() - self._start) * 1000
        if exc_type:
            self.status = "ERROR"
        request_id = None
        if has_request_context():
            stack = g.get("span_stack", [])
            if stack and stack[-1] is self:
                stack.pop()
            request_id = g.get("request_id")
        emit({"level": "INFO", "event": "span", "request_id": request_id, "span_id": self.span_id,
              "parent_span_id": self.parent, "name": self.name, "kind": self.kind,
              "duration_ms": round(self.duration_ms, 3), "status": self.status})
        return False


def p95(values):
    """Nearest rank: elemen ke-ceil(0,95 x n) setelah diurutkan."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


class Metrics:
    """Window = N request bisnis valid terakhir (berbasis jumlah, bukan waktu).

    Valid = status < 400 (berhasil) atau >= 500 (gangguan layanan). Status 4xx = input tidak valid,
    dihitung terpisah dan tidak masuk denominator success rate.
    """

    def __init__(self, window=50, min_samples=20, stale_seconds=60, error_threshold=0.05, latency_ms=300):
        if not (0 < min_samples <= window and stale_seconds > 0 and 0 <= error_threshold <= 1 and latency_ms > 0):
            raise ValueError("aturan alert tidak valid")
        self.lock = threading.Lock()
        self.events = deque(maxlen=window)
        self.window, self.min_samples, self.stale_seconds = window, min_samples, stale_seconds
        self.error_threshold, self.latency_ms = error_threshold, latency_ms
        self.valid_total = self.errors_total = self.invalid_total = 0

    def record(self, status, duration_ms, request_id):
        with self.lock:
            if 400 <= status < 500:
                self.invalid_total += 1
                return
            self.valid_total += 1
            self.errors_total += int(status >= 500)
            self.events.append({"status": status, "duration_ms": duration_ms,
                                "request_id": request_id, "ended_at": time.time()})

    def snapshot(self, now=None):
        now = time.time() if now is None else now
        with self.lock:
            events = list(self.events)
            totals = (self.valid_total, self.errors_total, self.invalid_total)
        n = len(events)
        rate = sum(e["status"] >= 500 for e in events) / n if n else None
        latency = p95([e["duration_ms"] for e in events])
        stale = not events or now - events[-1]["ended_at"] > self.stale_seconds
        reasons = []
        if n < self.min_samples:
            state = "NO_DATA"
            reasons.append("sampel kurang dari %d" % self.min_samples)
        elif stale:
            state = "NO_DATA"
            reasons.append("tidak ada traffic baru > %g detik" % self.stale_seconds)
        else:
            if rate > self.error_threshold:
                reasons.append("error rate di atas batas")
            if latency > self.latency_ms:
                reasons.append("P95 di atas batas")
            state = "FIRING" if reasons else "OK"
        return {
            "valid_total": totals[0], "errors_total": totals[1], "invalid_total": totals[2],
            "window_type": "N request bisnis valid terakhir", "window_size": self.window, "window_n": n,
            "success_pct": round(100 * (1 - rate), 2) if rate is not None else None,
            "error_pct": round(100 * rate, 2) if rate is not None else None,
            "p95_ms": round(latency, 3) if latency is not None else None,
            "p95_method": "nearest rank ceil(0.95*n)",
            "min_samples": self.min_samples, "stale_after_seconds": self.stale_seconds,
            "error_threshold_pct": round(100 * self.error_threshold, 2), "latency_threshold_ms": self.latency_ms,
            "alert": state, "reasons": reasons,
            "latest_request_id": events[-1]["request_id"] if events else None,
        }
