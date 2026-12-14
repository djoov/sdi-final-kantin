#!/usr/bin/env python3
"""Benchmark sederhana untuk eksperimen kinerja (baseline vs sesudah perbaikan).

Hanya pustaka standar agar bisa dijalankan di runner/host mana pun (seperti smoke.py).
Contoh:
  python3 scripts/bench.py --base-url http://127.0.0.1:8190 --scenario ringkasan -n 100 -c 4
  python3 scripts/bench.py --base-url http://127.0.0.1:8181 --scenario pesan

Skenario:
  ringkasan  GET  /api/ringkasan
  pesan      POST /api/pesanan dengan payload tetap (menu tersedia pertama, jumlah 1)

Definisi "valid" sama dengan dashboard (app/telemetry.py): status < 400 atau >= 500. Status 4xx dihitung
terpisah sebagai invalid_4xx dan tidak masuk latensi maupun error_rate. Kegagalan koneksi/timeout dihitung
sebagai gangguan layanan (errors_5xx). P50/P95 memakai nearest rank: elemen ke-ceil(q x n) setelah diurutkan.
Exit 0 = tidak ada 5xx, exit 1 = ada 5xx atau persiapan gagal.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

TIMEOUT = 5
P95_METHOD = "nearest rank ceil(0.95*n)"


def percentile(values, q):
    """Nearest rank: elemen ke-ceil(q x n) setelah diurutkan. None bila values kosong."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(1, math.ceil(q * len(ordered))) - 1]


def p95(values):
    return percentile(values, 0.95)


def get_json(base, path):
    with urlopen(Request(base + path, headers={"Accept": "application/json"}), timeout=TIMEOUT) as res:
        return json.load(res)


def one_request(base, method, path, body):
    """Satu request; mengembalikan (status, durasi_ms). Status 0 = koneksi gagal/timeout."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = Request(base + path, data=data, headers=headers, method=method)
    start = time.perf_counter()
    try:
        with urlopen(req, timeout=TIMEOUT) as res:
            res.read()
            status = res.status
    except HTTPError as err:
        err.read()
        status = err.code
    except (URLError, OSError):
        status = 0
    return status, (time.perf_counter() - start) * 1000


def build_scenario(base, name):
    if name == "ringkasan":
        return "GET", "/api/ringkasan", None
    menu = [m for m in get_json(base, "/api/menu").get("menu", []) if m.get("tersedia")]
    if not menu:
        raise RuntimeError("tidak ada menu tersedia untuk skenario pesan")
    return "POST", "/api/pesanan", {"nama_pemesan": "bench", "menu_id": menu[0]["id"], "jumlah": 1}


def summarize(scenario, n, concurrency, results, duration_s, version):
    ok = sum(1 for s, _ in results if 0 < s < 400)
    errors = sum(1 for s, _ in results if s == 0 or s >= 500)
    invalid = sum(1 for s, _ in results if 400 <= s < 500)
    latencies = [d for s, d in results if not 400 <= s < 500]
    valid = ok + errors
    p50, p95_ms = percentile(latencies, 0.5), p95(latencies)
    return {
        "scenario": scenario, "version": version.get("version"), "commit": version.get("commit"),
        "environment": version.get("environment"), "n": n, "concurrency": concurrency,
        "ok": ok, "errors_5xx": errors, "invalid_4xx": invalid,
        "error_rate": round(errors / valid, 4) if valid else None,
        "duration_s": round(duration_s, 3), "throughput_rps": round(n / duration_s, 2) if duration_s else None,
        "p50_ms": round(p50, 3) if p50 is not None else None,
        "p95_ms": round(p95_ms, 3) if p95_ms is not None else None,
        "p95_method": P95_METHOD,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", required=True)
    p.add_argument("-n", type=int, default=100, help="jumlah request (default 100)")
    p.add_argument("-c", type=int, default=4, help="concurrency (default 4)")
    p.add_argument("--scenario", choices=["ringkasan", "pesan"], required=True)
    a = p.parse_args()
    if a.n < 1 or a.c < 1:
        p.error("-n dan -c harus >= 1")
    base = a.base_url.rstrip("/")
    try:
        version = get_json(base, "/version")
        method, path, body = build_scenario(base, a.scenario)
    except (URLError, OSError, RuntimeError, ValueError) as err:
        print("persiapan gagal: %s" % err, file=sys.stderr)
        return 1
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=a.c) as pool:
        results = list(pool.map(lambda _: one_request(base, method, path, body), range(a.n)))
    duration = time.perf_counter() - start
    summary = summarize(a.scenario, a.n, a.c, results, duration, version)
    if summary["ok"] + summary["errors_5xx"] < a.n:
        print("peringatan: hanya %d request valid dari %d" % (summary["ok"] + summary["errors_5xx"], a.n), file=sys.stderr)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if summary["errors_5xx"] else 0


if __name__ == "__main__":
    sys.exit(main())
