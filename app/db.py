"""Penyimpanan SQLite (satu file di volume /data). Setiap operasi dicatat sebagai span db.*.

Skema hanya ditambah (CREATE IF NOT EXISTS), tidak pernah diubah destruktif, agar rollback
v1.1.0 -> v1.0.0 aman terhadap data yang sama.
"""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from flask import current_app, g

from .telemetry import Span

STATUS = ("diproses", "siap")

SCHEMA = """
CREATE TABLE IF NOT EXISTS menu (
    id       INTEGER PRIMARY KEY,
    nama     TEXT    NOT NULL UNIQUE,
    kategori TEXT    NOT NULL,
    harga    INTEGER NOT NULL CHECK (harga > 0),
    tersedia INTEGER NOT NULL DEFAULT 1 CHECK (tersedia IN (0, 1))
);
CREATE TABLE IF NOT EXISTS pesanan (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nama_pemesan TEXT    NOT NULL,
    menu_id      INTEGER NOT NULL REFERENCES menu(id),
    jumlah       INTEGER NOT NULL CHECK (jumlah BETWEEN 1 AND 10),
    total        INTEGER NOT NULL CHECK (total > 0),
    status       TEXT    NOT NULL DEFAULT 'diproses' CHECK (status IN ('diproses', 'siap')),
    dibuat_pada  TEXT    NOT NULL,
    siap_pada    TEXT
);
CREATE INDEX IF NOT EXISTS idx_pesanan_status ON pesanan(status);
"""

# Data sintetis. Satu menu sengaja tidak tersedia untuk menguji aturan bisnis.
SEED_MENU = [
    ("Nasi Goreng Telur", "Makanan", 15000, 1),
    ("Mie Ayam", "Makanan", 13000, 1),
    ("Ayam Geprek", "Makanan", 17000, 1),
    ("Soto Ayam", "Makanan", 14000, 0),
    ("Es Teh Manis", "Minuman", 4000, 1),
    ("Jus Jeruk", "Minuman", 8000, 1),
]


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path):
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # v1.1.1 (eksperimen kinerja): pada mode WAL, NORMAL tidak fsync di setiap commit, cukup saat checkpoint.
    # Database tetap tidak bisa korup; risikonya hanya transaksi terakhir hilang bila mesin mati mendadak
    # (bukan bila proses aplikasi crash). Baseline: db.insert_pesanan ~96% waktu POST /api/pesanan.
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def init_db(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT OR IGNORE INTO menu (nama, kategori, harga, tersedia) VALUES (?, ?, ?, ?)", SEED_MENU)
    conn.close()


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _span(op):
    return Span("db." + op, "client")


def ping():
    with _span("ping"):
        return get_db().execute("SELECT 1").fetchone()[0] == 1


def list_menu():
    with _span("list_menu"):
        return [dict(r) for r in get_db().execute("SELECT * FROM menu ORDER BY kategori, nama")]


def get_menu(menu_id):
    with _span("get_menu"):
        row = get_db().execute("SELECT * FROM menu WHERE id = ?", (menu_id,)).fetchone()
        return dict(row) if row else None


_PESANAN_SELECT = """
SELECT p.id, p.nama_pemesan, p.menu_id, m.nama AS menu, p.jumlah, p.total, p.status,
       p.dibuat_pada, p.siap_pada
FROM pesanan p JOIN menu m ON m.id = p.menu_id
"""


def insert_pesanan(nama_pemesan, menu, jumlah):
    db = get_db()
    with _span("insert_pesanan"):
        cur = db.execute(
            "INSERT INTO pesanan (nama_pemesan, menu_id, jumlah, total, status, dibuat_pada) "
            "VALUES (?, ?, ?, ?, 'diproses', ?)",
            (nama_pemesan, menu["id"], jumlah, menu["harga"] * jumlah, now_iso()))
        db.commit()
        return cur.lastrowid


def get_pesanan(pesanan_id):
    with _span("get_pesanan"):
        row = get_db().execute(_PESANAN_SELECT + " WHERE p.id = ?", (pesanan_id,)).fetchone()
        return dict(row) if row else None


def list_pesanan(limit=200, status=None):
    """Daftar pesanan terbaru; `status` opsional (salah satu STATUS) memakai idx_pesanan_status."""
    if status is not None and status not in STATUS:
        raise ValueError("status tidak dikenal")
    where, params = (" WHERE p.status = ?", (status, limit)) if status else ("", (limit,))
    with _span("list_pesanan"):
        rows = get_db().execute(_PESANAN_SELECT + where + " ORDER BY p.id DESC LIMIT ?", params)
        return [dict(r) for r in rows]


def jumlah_per_status():
    with _span("count_per_status"):
        counts = {s: 0 for s in STATUS}
        for row in get_db().execute("SELECT status, COUNT(*) AS n FROM pesanan GROUP BY status"):
            counts[row["status"]] = row["n"]
        return counts


def mark_siap(pesanan_id):
    """Transisi atomik diproses -> siap. Mengembalikan jumlah baris yang berubah (0 atau 1)."""
    db = get_db()
    with _span("update_status_siap"):
        cur = db.execute(
            "UPDATE pesanan SET status = 'siap', siap_pada = ? WHERE id = ? AND status = 'diproses'",
            (now_iso(), pesanan_id))
        db.commit()
        return cur.rowcount


def ringkasan():
    db = get_db()
    per_status = jumlah_per_status()
    with _span("ringkasan"):
        totals = db.execute("SELECT COUNT(*) AS n, COALESCE(SUM(total), 0) AS nilai, "
                            "COALESCE(SUM(jumlah), 0) AS porsi FROM pesanan").fetchone()
        terlaris = [dict(r) for r in db.execute(
            "SELECT m.nama AS menu, SUM(p.jumlah) AS porsi, SUM(p.total) AS nilai "
            "FROM pesanan p JOIN menu m ON m.id = p.menu_id "
            "GROUP BY p.menu_id ORDER BY porsi DESC, m.nama LIMIT 3")]
    return {"total_pesanan": totals["n"], "total_porsi": totals["porsi"], "total_nilai": totals["nilai"],
            "per_status": per_status, "menu_terlaris": terlaris}
