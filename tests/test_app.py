import json
import time

import pytest

from app import create_app
from app.config import load_config
from app.telemetry import Metrics, p95


@pytest.fixture
def make_app(tmp_path):
    def factory(**overrides):
        base = {"DATABASE_PATH": str(tmp_path / "kantin.db"), "APP_ENV": "test",
                "GIT_COMMIT": "abc1234def", "APP_VERSION": "1.0.0", "TESTING": True}
        base.update(overrides)
        return create_app(base)
    return factory


@pytest.fixture
def client(make_app):
    return make_app().test_client()


def pesan(client, **kw):
    body = {"nama_pemesan": "Budi", "menu_id": 1, "jumlah": 2, **kw}
    return client.post("/api/pesanan", json=body)


def menu_by_name(client, nama):
    return next(m for m in client.get("/api/menu").get_json()["menu"] if m["nama"] == nama)


# ---------- transaksi bisnis ----------

def test_transaksi_sukses_total_dihitung_server(client):
    nasgor = menu_by_name(client, "Nasi Goreng Telur")
    res = pesan(client, menu_id=nasgor["id"], jumlah=3, total=1)
    assert res.status_code == 201
    p = res.get_json()["pesanan"]
    assert p["status"] == "diproses"
    assert p["total"] == nasgor["harga"] * 3
    assert client.get("/api/pesanan/%d" % p["id"]).get_json()["pesanan"]["menu"] == "Nasi Goreng Telur"


@pytest.mark.parametrize("body", [
    {"nama_pemesan": "", "menu_id": 1, "jumlah": 1},
    {"nama_pemesan": "x" * 41, "menu_id": 1, "jumlah": 1},
    {"nama_pemesan": "Ani", "menu_id": "abc", "jumlah": 1},
    {"nama_pemesan": "Ani", "menu_id": 1, "jumlah": 0},
    {"nama_pemesan": "Ani", "menu_id": 1, "jumlah": 11},
    {"nama_pemesan": "Ani", "menu_id": 1, "jumlah": True},
    {"nama_pemesan": "Ani", "menu_id": 1},
])
def test_input_tidak_valid_ditolak_400(client, body):
    res = client.post("/api/pesanan", json=body)
    assert res.status_code == 400
    assert "error" in res.get_json()
    assert client.get("/api/pesanan").get_json()["pesanan"] == []


def test_body_bukan_json_400(client):
    assert client.post("/api/pesanan", data="bukan json", content_type="text/plain").status_code == 400


def test_aturan_bisnis_menu_habis_tidak_bisa_dipesan(client):
    soto = menu_by_name(client, "Soto Ayam")
    assert soto["tersedia"] == 0
    res = pesan(client, menu_id=soto["id"])
    assert res.status_code == 422
    assert "habis" in res.get_json()["error"]


def test_menu_tidak_ada_404(client):
    assert pesan(client, menu_id=999).status_code == 404


def test_status_hanya_bisa_diproses_ke_siap_sekali(client):
    pid = pesan(client).get_json()["pesanan"]["id"]
    res = client.post("/api/pesanan/%d/siap" % pid)
    assert res.status_code == 200
    assert res.get_json()["pesanan"]["status"] == "siap"
    assert res.get_json()["pesanan"]["siap_pada"]
    assert client.post("/api/pesanan/%d/siap" % pid).status_code == 409
    assert client.post("/api/pesanan/999/siap").status_code == 404


def _tiga_pesanan_satu_siap(client):
    ids = [pesan(client, nama_pemesan="P%d" % i).get_json()["pesanan"]["id"] for i in range(3)]
    client.post("/api/pesanan/%d/siap" % ids[1])
    return ids


@pytest.mark.parametrize("status,expected", [("siap", 1), ("diproses", 2), ("", 3), ("SIAP", 1)])
def test_filter_status_api(client, status, expected):
    _tiga_pesanan_satu_siap(client)
    body = client.get("/api/pesanan", query_string={"status": status}).get_json()
    assert body["jumlah"] == expected == len(body["pesanan"])
    if status:
        assert {p["status"] for p in body["pesanan"]} == {status.lower()}
        assert body["filter"]["status"] == status.lower()
    else:
        assert body["filter"]["status"] is None


def test_filter_status_tidak_dikenal_400_dan_dihitung_input_tidak_valid(client):
    res = client.get("/api/pesanan?status=batal")
    assert res.status_code == 400
    assert "diproses, siap" in res.get_json()["error"]
    assert client.get("/metrics.json").get_json()["invalid_total"] == 1


def test_filter_status_halaman_pesanan(client):
    ids = _tiga_pesanan_satu_siap(client)
    page = client.get("/pesanan?status=siap").get_data(as_text=True)
    assert "P1" in page and "P0" not in page and "P2" not in page
    assert client.get("/pesanan?status=siap").status_code == 200
    bad = client.get("/pesanan?status=batal")
    assert bad.status_code == 400
    assert "status harus salah satu" in bad.get_data(as_text=True)
    assert len(ids) == 3


def test_konteks_templat_untuk_ui_filter(make_app):
    app = make_app()
    c = app.test_client()
    _tiga_pesanan_satu_siap(c)
    captured = {}
    from flask import template_rendered

    def record(sender, template, context, **extra):
        captured.update(context)
    template_rendered.connect(record, app)
    c.get("/pesanan?status=diproses")
    template_rendered.disconnect(record, app)
    assert captured["status_filter"] == "diproses"
    assert tuple(captured["status_options"]) == ("diproses", "siap")
    assert captured["jumlah_per_status"] == {"diproses": 2, "siap": 1}


def test_ringkasan_menghitung_status_dan_nilai(client):
    es = menu_by_name(client, "Es Teh Manis")
    mie = menu_by_name(client, "Mie Ayam")
    a = pesan(client, menu_id=es["id"], jumlah=4).get_json()["pesanan"]["id"]
    pesan(client, menu_id=mie["id"], jumlah=1)
    client.post("/api/pesanan/%d/siap" % a)
    r = client.get("/api/ringkasan").get_json()["ringkasan"]
    assert r["total_pesanan"] == 2
    assert r["per_status"] == {"diproses": 1, "siap": 1}
    assert r["total_porsi"] == 5
    assert r["total_nilai"] == es["harga"] * 4 + mie["harga"]
    assert r["menu_terlaris"][0]["menu"] == "Es Teh Manis"


def test_tiga_layar_dan_alur_form(client):
    for path in ["/", "/pesanan", "/ringkasan"]:
        assert client.get(path).status_code == 200
    res = client.post("/pesan", data={"nama_pemesan": "Citra", "menu_id": "2", "jumlah": "1"})
    assert res.status_code == 303
    page = client.get("/pesanan").get_data(as_text=True)
    assert "Citra" in page and "Tandai siap" in page
    assert client.post("/pesanan/1/siap").status_code == 303
    assert "status-siap" in client.get("/pesanan").get_data(as_text=True)
    bad = client.post("/pesan", data={"nama_pemesan": "", "menu_id": "2", "jumlah": "1"})
    assert bad.status_code == 400


def test_data_persisten_setelah_app_dibuat_ulang(make_app):
    pid = pesan(make_app().test_client()).get_json()["pesanan"]["id"]
    again = make_app().test_client()
    assert again.get("/api/pesanan/%d" % pid).status_code == 200
    assert len(again.get("/api/menu").get_json()["menu"]) == 6  # seed tidak terduplikasi


# ---------- operasional ----------

def test_health_ready_version(client):
    assert client.get("/health").get_json()["status"] == "up"
    assert client.get("/ready").get_json()["database"] == "ok"
    v = client.get("/version").get_json()
    assert (v["version"], v["commit"], v["environment"]) == ("1.0.0", "abc1234def", "test")


def test_request_id_di_header_body_dan_diteruskan(client):
    res = client.get("/api/menu", headers={"X-Request-ID": "demo-req-12345"})
    assert res.headers["X-Request-ID"] == "demo-req-12345"
    assert res.get_json()["request_id"] == "demo-req-12345"
    generated = client.get("/api/menu", headers={"X-Request-ID": "bad id!"}).headers["X-Request-ID"]
    assert len(generated) == 32


def test_log_json_dan_span_db_berkaitan_tanpa_data_pribadi(client, capsys):
    capsys.readouterr()
    rid = pesan(client, nama_pemesan="RahasiaPribadi").headers["X-Request-ID"]
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    req = [x for x in lines if x["event"] == "request" and x["request_id"] == rid][0]
    assert {"timestamp", "service", "request_id", "route", "status", "duration_ms"} <= set(req)
    assert req["route"] == "/api/pesanan" and req["status"] == 201
    spans = {x["name"]: x for x in lines if x["event"] == "span" and x["request_id"] == rid}
    assert spans["db.insert_pesanan"]["parent_span_id"] == spans["http.request"]["span_id"]
    assert spans["http.request"]["span_id"] == req["span_id"]
    assert "RahasiaPribadi" not in json.dumps(lines)


def test_metrics_memisahkan_4xx_dari_gangguan(client):
    pesan(client)
    pesan(client, jumlah=99)
    client.get("/health")
    m = client.get("/metrics.json").get_json()
    assert (m["valid_total"], m["errors_total"], m["invalid_total"]) == (1, 0, 1)
    assert m["alert"] == "NO_DATA"


def test_fault_error_staging_503_dan_alert_firing(make_app):
    c = make_app(APP_ENV="staging", FAULT_MODE="error", SECRET_KEY="s" * 40,
                 METRICS_MIN_SAMPLES=5, METRICS_WINDOW=5).test_client()
    for _ in range(5):
        res = c.get("/api/menu")
        assert res.status_code == 503 and res.get_json()["simulasi"] is True
    assert c.get("/health").status_code == 200
    m = c.get("/metrics.json").get_json()
    assert m["alert"] == "FIRING" and m["error_pct"] == 100


def test_fault_tidak_boleh_di_production():
    with pytest.raises(ValueError):
        load_config({"APP_ENV": "production", "FAULT_MODE": "error", "SECRET_KEY": "s" * 40})


def test_staging_wajib_secret_file():
    with pytest.raises(ValueError):
        load_config({"APP_ENV": "staging", "SECRET_KEY_FILE": ""})


def test_p95_nearest_rank_dan_aturan_alert():
    assert p95([10] * 19 + [400]) == 10
    assert p95([10] * 18 + [400] * 2) == 400
    m = Metrics(window=20, min_samples=20, latency_ms=300)
    for _ in range(19):
        m.record(200, 10, "r")
    assert m.snapshot()["alert"] == "NO_DATA"
    m.record(200, 10, "r")
    assert m.snapshot()["alert"] == "OK"
    m.record(503, 10, "r")  # 1/20 = 5% belum melewati batas
    assert m.snapshot()["alert"] == "OK"
    m.record(503, 10, "r")
    assert m.snapshot()["alert"] == "FIRING"
    assert m.snapshot(now=time.time() + 61)["alert"] == "NO_DATA"


def test_ui_filter_tab_dan_hitungan_di_halaman_pesanan(client):
    _tiga_pesanan_satu_siap(client)
    page = client.get("/pesanan?status=diproses").get_data(as_text=True)
    assert 'aria-label="Filter status pesanan"' in page
    assert page.count('aria-current="true"') == 1
    assert 'href="/pesanan?status=siap"' in page
    assert "P0" in page and "P2" in page and "P1" not in page
    semua = client.get("/pesanan").get_data(as_text=True)
    assert semua.count('aria-current="true"') == 1
    assert "P0" in semua and "P1" in semua and "P2" in semua


def test_ui_filter_kosong_menampilkan_pesan_dan_tautan_semua(client):
    pesan(client)
    page = client.get("/pesanan?status=siap").get_data(as_text=True)
    assert "Tidak ada pesanan berstatus" in page
    assert "Tampilkan semua" in page
    assert "Belum ada pesanan" not in page


def test_filter_tetap_setelah_tandai_siap_dari_halaman_pesanan(client):
    ids = _tiga_pesanan_satu_siap(client)
    page = client.get("/pesanan?status=diproses").get_data(as_text=True)
    assert 'name="status" value="diproses"' in page
    res = client.post("/pesanan/%d/siap" % ids[0], data={"status": "diproses"})
    assert res.status_code == 303
    assert "status=diproses" in res.headers["Location"]
    # tanpa filter -> kembali ke daftar semua; nilai tidak valid diabaikan (bukan 400)
    assert client.post("/pesanan/%d/siap" % ids[2], data={"status": ""}).headers["Location"].endswith("/pesanan")
    res = client.post("/pesanan/%d/siap" % ids[1], data={"status": "batal"})
    assert res.status_code == 303 and res.headers["Location"].endswith("/pesanan")


def test_filter_tetap_saat_tandai_siap_gagal(client):
    ids = _tiga_pesanan_satu_siap(client)
    res = client.post("/pesanan/%d/siap" % ids[1], data={"status": "siap"})  # sudah siap -> 409
    assert res.status_code == 303
    assert "status=siap" in res.headers["Location"]


def test_koneksi_sqlite_wal_dan_synchronous_normal(tmp_path):
    """v1.1.1: WAL + synchronous=NORMAL (1) di setiap koneksi; foreign key tetap aktif."""
    from app import db
    path = str(tmp_path / "kantin.db")
    db.init_db(path)
    conn = db.connect(path)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 1
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()
