# Kantin Kampus — Final Project SDI (Kelompok 1)

Aplikasi web pemesanan kantin sederhana untuk membuktikan siklus rilis: build → rilis → pantau → pulihkan.
Anggota: Nur Akhmad Van Jouvi (2314000024), Masdani.

> Status: versi terkini ada di file `VERSION`, riwayat perubahan di [CHANGELOG.md](CHANGELOG.md),
> dan run rilis di tab **Actions** (workflow Release). Drill pipeline gagal didokumentasikan di issue #7.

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

## Dokumentasi
- [docs/runbook.md](docs/runbook.md): rilis, rollback, backup, restore, dan troubleshooting.
- [docs/arsitektur.md](docs/arsitektur.md): diagram alur GitHub, mesin target, dan isi aplikasi.

## Prasyarat
- **Git**
- **Python 3.12** (diuji dengan 3.12.6; image container memakai `python:3.12-slim`)
- **Docker** (Engine atau Desktop), hanya untuk bagian container dan Deploy. Tidak diperlukan untuk menjalankan lokal biasa.
- Port **8190** harus bebas.

## Menjalankan lokal (tanpa container)
```bash
git clone https://github.com/djoov/sdi-final-kantin.git
cd sdi-final-kantin
```
Linux / macOS / Git Bash:
```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest
python -m flask --app app.wsgi run --port 8190
```
Windows PowerShell (jalankan satu per satu; PowerShell 5.1 tidak mengenal `&&`):
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest
python -m flask --app app.wsgi run --port 8190
```
Bila aktivasi ditolak dengan pesan "running scripts is disabled", jalankan
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` lalu ulangi aktivasinya.

Buka tiga layar: `http://127.0.0.1:8190/` (Menu), `/pesanan` dan `/ringkasan`. Badge di kanan atas harus
bertuliskan **LOCAL** dan versi sesuai file `VERSION`. Hentikan server dengan Ctrl+C.

## Menjalankan sebagai container (lokal)
Hanya untuk uji lokal; staging dan production dipasang lewat pipeline (lihat bagian Deploy).
```bash
docker build -t kantin:local --build-arg APP_VERSION=$(cat VERSION) .
docker run --rm -p 8190:8000 kantin:local
```
PowerShell:
```powershell
$v = (Get-Content VERSION).Trim()
docker build -t kantin:local --build-arg APP_VERSION=$v .
docker run --rm -p 8190:8000 kantin:local
```
Buka `http://127.0.0.1:8190/version`: `version` sesuai `VERSION` dan `environment` bernilai `local`.
Tanpa `--build-arg APP_VERSION`, versi yang tampil adalah `dev`.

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
