import importlib.util
from pathlib import Path
import random

from app.telemetry import p95

_spec = importlib.util.spec_from_file_location("bench", Path(__file__).resolve().parent.parent / "scripts" / "bench.py")
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)


def test_p95_bench_nearest_rank_sama_dengan_dashboard():
    assert bench.p95([10] * 19 + [400]) == 10
    assert bench.p95([10] * 18 + [400] * 2) == 400
    assert bench.p95([]) is None
    rng = random.Random(1)
    for n in (1, 2, 19, 20, 50, 100, 101):
        values = [rng.uniform(1, 500) for _ in range(n)]
        assert bench.p95(values) == p95(values)
    assert bench.percentile(list(range(1, 101)), 0.5) == 50
    assert bench.percentile(list(range(1, 101)), 0.95) == 95


def test_summarize_menghitung_4xx_terpisah_dari_latensi_dan_error_rate():
    results = [(200, 10.0)] * 18 + [(503, 400.0)] + [(422, 1.0)]
    s = bench.summarize("pesan", 20, 4, results, 2.0, {"version": "1.1.0", "commit": "abc"})
    assert (s["ok"], s["errors_5xx"], s["invalid_4xx"]) == (18, 1, 1)
    assert s["error_rate"] == round(1 / 19, 4)
    assert s["p95_ms"] == 400.0 and s["p95_method"] == "nearest rank ceil(0.95*n)"
    assert s["throughput_rps"] == 10.0
