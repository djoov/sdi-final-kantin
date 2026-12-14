# Kantin Kampus — Final Project SDI (Kelompok 1)

Aplikasi web pemesanan kantin sederhana untuk membuktikan siklus rilis: build → rilis → pantau → pulihkan.
Anggota: Nur Akhmad Van Jouvi (2314000024), Masdani.

> Status: **v1.0.0** sudah dirilis lewat pipeline GitHub Actions (test → build → GHCR → staging → persetujuan → production)
> dan berjalan di mesin target. **v1.1.0** (filter status pesanan) sedang disiapkan di branch `release/v1.1.0`.
> Drill pipeline gagal (issue #7) sudah dijalankan. Perubahan tiap versi ada di [CHANGELOG.md](CHANGELOG.md).

## Fitur bisnis
| Layar | Fungsi |
|---|---|
| Menu (`/`) | Menu dari data seed; buat pesanan (nama, menu, jumlah porsi) |
| Pesanan (`/pesanan`) | Daftar pesanan; ubah status **diproses → siap** |
| Ringkasan (`/ringkasan`) | Jumlah per status, total porsi, nilai pesanan, menu terlaris |

Entitas: `menu` (seed) dan `pesanan`. Aturan bisnis: jumlah 1–10, menu habis tidak bisa dipesan (422),
status hanya diproses → siap sekali (409), total dihitung server.

| API | Keterangan |
|---|---|
| `GET /api/menu` | Daftar menu |
| `GET /api/pesanan[?status=diproses\|siap]` | Daftar pesanan, filter status opsional (v1.1.0); status lain → 400 |
| `POST /api/pesanan` | Body `{"nama_pemesan", "menu_id", "jumlah"}` → 201 |
| `GET /api/pesanan/<id>` | Detail pesanan |
| `POST /api/pesanan/<id>/siap` | Ubah status diproses → siap |
| `GET /api/ringkasan` | Ringkasan per status, porsi, nilai, menu terlaris |

## Endpoint operasional
`/health` (proses), `/ready` (database), `/version` (versi, commit, environment), `/metrics.json`, `/dashboard`.
Setiap respons membawa header `X-Request-ID`; log JSON per baris ke stdout (request + span `db.*`).

## Menjalankan lokal (tanpa container)
```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest
python -m flask --app app.wsgi run --port 8190    # http://127.0.0.1:8190
```

## Benchmark (eksperimen kinerja)
`scripts/bench.py` (pustaka standar saja) mengirim request ke server yang sedang berjalan dan mencetak JSON:
skenario, versi/commit dari `/version`, jumlah ok / 5xx / 4xx, `error_rate`, durasi, throughput, P50 dan P95.
P95 memakai nearest rank `ceil(0.95*n)`, sama dengan dashboard (`app/telemetry.py`), jadi hasilnya bisa dibandingkan.
Status 4xx dihitung terpisah (invalid) dan tidak masuk latensi; kegagalan koneksi dihitung sebagai 5xx. Exit code 1 bila ada 5xx.
```bash
python scripts/bench.py --base-url http://127.0.0.1:8190 --scenario ringkasan -n 100 -c 4   # GET /api/ringkasan
python scripts/bench.py --base-url http://127.0.0.1:8190 --scenario pesan                    # POST /api/pesanan, payload tetap
```
Skenario `pesan` menambah `n` pesanan ke database. Untuk baseline dan sesudah perbaikan pakai `-n`, `-c`, mesin, dan kondisi awal data yang sama.

## Deploy (staging & production demo di satu mesin)
Prasyarat: Docker + Compose v2, bash, python3. Image dari pipeline: `ghcr.io/<owner>/<repo>@sha256:<digest>`.
```bash
bash scripts/deploy.sh staging    ghcr.io/<owner>/<repo>@sha256:<digest>
bash scripts/deploy.sh production ghcr.io/<owner>/<repo>@sha256:<digest>
bash scripts/rollback.sh staging
bash scripts/backup.sh staging
bash scripts/restore.sh staging ~/kantin-deploy/staging/backups/<file>.db
```
| | staging | production demo |
|---|---|---|
| Compose project / volume | `kantin-staging` / `kantin-staging_data` | `kantin-prod` / `kantin-prod_data` |
| Port | `127.0.0.1:8181` | `127.0.0.1:8182` |
| Secret | `~/kantin-deploy/staging/secret_key.txt` | `~/kantin-deploy/production/secret_key.txt` |
| Fault terkontrol | boleh (`--fault error\|slow`) | ditolak |
