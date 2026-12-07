#!/usr/bin/env python3
"""Ukur downtime selama deploy: polling URL tiap interval sampai menerima SIGTERM/SIGINT.

Output JSON: jumlah probe, jumlah gagal, durasi gangguan terpanjang (ms) beserta waktu mulai/selesai.
"""
import argparse
from datetime import datetime, timezone
import json
import signal
import sys
import time
from urllib.request import urlopen

stop = False


def _stop(*_):
    global stop
    stop = True


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="milliseconds")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", required=True)
    p.add_argument("--interval", type=float, default=0.2)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    probes = failures = 0
    outage_start = None
    longest = (0.0, None, None)
    while not stop:
        now = time.time()
        try:
            with urlopen(a.url, timeout=1) as res:
                ok = res.status == 200
        except Exception:
            ok = False
        probes += 1
        if ok and outage_start is not None:
            span = now - outage_start
            if span > longest[0]:
                longest = (span, outage_start, now)
            outage_start = None
        elif not ok:
            failures += 1
            outage_start = outage_start or now
        time.sleep(a.interval)
    if outage_start is not None:
        now = time.time()
        if now - outage_start > longest[0]:
            longest = (now - outage_start, outage_start, None)
    result = {"url": a.url, "interval_s": a.interval, "probes": probes, "failed_probes": failures,
              "longest_outage_ms": round(longest[0] * 1000), "outage_start": iso(longest[1]) if longest[1] else None,
              "outage_end": iso(longest[2]) if longest[2] else None}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
