"""Alat data yang dijalankan di dalam container lewat `docker compose exec -T app python -m app.backup ...`.

  dump               tulis salinan konsisten database (SQLite backup API) ke stdout
  load               baca file backup dari stdin, validasi, lalu salin ke database aktif
  stats              jumlah record (JSON) untuk bukti sebelum/sesudah
  drill-hapus ID     hapus satu pesanan; HANYA untuk drill di staging/salinan uji

Database hanya dibaca dari DATABASE_PATH; file backup tidak pernah ditulis ke dalam image.
"""
import json
import os
import sqlite3
import sys
import tempfile

DB = os.environ.get("DATABASE_PATH", "/data/kantin.db")
MAGIC = b"SQLite format 3\x00"


def stats():
    with sqlite3.connect(DB) as conn:
        menu = conn.execute("SELECT COUNT(*) FROM menu").fetchone()[0]
        pesanan, max_id = conn.execute("SELECT COUNT(*), COALESCE(MAX(id), 0) FROM pesanan").fetchone()
        ids = [r[0] for r in conn.execute("SELECT id FROM pesanan ORDER BY id")]
    print(json.dumps({"database": DB, "menu": menu, "pesanan": pesanan, "max_pesanan_id": max_id,
                      "pesanan_ids": ids}))


def dump():
    with tempfile.TemporaryDirectory() as tmp:
        target = os.path.join(tmp, "backup.db")
        src, dst = sqlite3.connect(DB), sqlite3.connect(target)
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
        with open(target, "rb") as f:
            sys.stdout.buffer.write(f.read())
    sys.stdout.buffer.flush()


def load():
    data = sys.stdin.buffer.read()
    if not data.startswith(MAGIC):
        raise SystemExit("ERROR: input bukan file SQLite")
    with tempfile.TemporaryDirectory() as tmp:
        source = os.path.join(tmp, "restore.db")
        with open(source, "wb") as f:
            f.write(data)
        src = sqlite3.connect(source)
        if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("ERROR: integrity_check backup gagal")
        tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not {"menu", "pesanan"} <= tables:
            raise SystemExit("ERROR: backup tidak berisi tabel menu/pesanan")
        dst = sqlite3.connect(DB, timeout=10)
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
    stats()


def drill_hapus(pesanan_id):
    if os.environ.get("APP_ENV") == "production":
        raise SystemExit("ERROR: drill-hapus ditolak di production")
    with sqlite3.connect(DB) as conn:
        deleted = conn.execute("DELETE FROM pesanan WHERE id = ?", (int(pesanan_id),)).rowcount
    print(json.dumps({"drill_hapus": int(pesanan_id), "deleted": deleted, "simulasi": True}))


if __name__ == "__main__":
    args = sys.argv[1:]
    commands = {"stats": stats, "dump": dump, "load": load}
    if len(args) == 1 and args[0] in commands:
        commands[args[0]]()
    elif len(args) == 2 and args[0] == "drill-hapus":
        drill_hapus(args[1])
    else:
        raise SystemExit(__doc__)
