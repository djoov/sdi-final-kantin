#!/usr/bin/env python3
"""Smoke test pasca-deploy: cek versi + satu transaksi bisnis nyata (buat pesanan lalu baca ulang).

Hanya pustaka standar agar bisa dijalankan di runner/host mana pun.
Contoh: python3 scripts/smoke.py --url http://127.0.0.1:8181 --expect-version 1.0.0 --expect-commit abc123
Exit 0 = lolos, 1 = gagal.
"""
import argparse
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def call(base, path, body=None, retries=0):
    data = json.dumps(body).encode() if body is not None else None
    req = Request(base + path, data=data, headers={"Content-Type": "application/json", "Accept": "application/json"})
    for attempt in range(retries + 1):
        try:
            with urlopen(req, timeout=5) as res:
                return res.status, json.load(res), res.headers.get("X-Request-ID")
        except HTTPError as err:
            return err.code, json.load(err), err.headers.get("X-Request-ID")
        except (URLError, OSError):
            if attempt == retries:
                raise
            time.sleep(1)
    raise RuntimeError("unreachable")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", required=True)
    p.add_argument("--expect-version")
    p.add_argument("--expect-commit")
    p.add_argument("--wait", type=int, default=30, help="detik menunggu /ready")
    a = p.parse_args()
    base = a.url.rstrip("/")
    result = {"url": base, "checks": []}

    def check(name, ok, detail):
        result["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            raise AssertionError(name + ": " + json.dumps(detail, ensure_ascii=False))

    try:
        status, body, _ = call(base, "/ready", retries=a.wait)
        check("ready", status == 200, body)
        status, version, _ = call(base, "/version")
        check("version_status", status == 200, version)
        if a.expect_version:
            check("version_match", version.get("version") == a.expect_version,
                  {"expected": a.expect_version, "actual": version.get("version")})
        if a.expect_commit:
            check("commit_match", str(version.get("commit", "")).startswith(a.expect_commit),
                  {"expected": a.expect_commit, "actual": version.get("commit")})
        result["version"] = version
        status, menu, _ = call(base, "/api/menu")
        tersedia = [m for m in menu.get("menu", []) if m.get("tersedia")]
        check("menu_available", status == 200 and tersedia, {"status": status, "tersedia": len(tersedia)})
        item = tersedia[0]
        order = {"nama_pemesan": "SMOKE " + time.strftime("%H%M%S"), "menu_id": item["id"], "jumlah": 1}
        status, created, rid = call(base, "/api/pesanan", order)
        check("create_order", status == 201 and created["pesanan"]["total"] == item["harga"],
              {"status": status, "body": created})
        pid = created["pesanan"]["id"]
        status, fetched, _ = call(base, "/api/pesanan/%d" % pid)
        check("read_order", status == 200 and fetched["pesanan"]["id"] == pid, {"status": status, "id": pid})
        result.update(ok=True, pesanan_id=pid, request_id=rid)
    except (AssertionError, URLError, OSError, KeyError, ValueError) as err:
        result.update(ok=False, error=str(err))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
