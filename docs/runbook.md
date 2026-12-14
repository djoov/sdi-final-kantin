# Runbook — Kantin Kampus

Panduan operasional untuk rilis, rollback, backup, restore, dan pemecahan masalah. Setiap prosedur berisi:
**kapan dipakai**, **prasyarat**, **perintah**, **cara verifikasi**, dan **apa yang dilakukan bila gagal**.
Diagram arsitektur ada di [arsitektur.md](arsitektur.md).

## Referensi cepat

| | staging | production demo |
|---|---|---|
| Compose project | `kantin-staging` | `kantin-prod` |
| URL (di mesin target) | `http://127.0.0.1:8181` | `http://127.0.0.1:8182` |
| Volume data | `kantin-staging_data` | `kantin-prod_data` |
| Folder status | `~/kantin-deploy/staging/` | `~/kantin-deploy/production/` |
| Fault terkontrol | boleh (`--fault error\|slow`) | ditolak |

Isi folder status tiap environment (`$KANTIN_HOME`, default `~/kantin-deploy`):
- `current.env` dan `previous.env`: image (berdigest) dan konfigurasi rilis aktif dan sebelumnya.
- `history.jsonl`: satu baris JSON per deploy (versi, commit, hasil, `downtime_ms`).
- `releases/<waktu-UTC>/`: `release.env`, `compose-up.log`, `downtime.json`, `smoke.json`.
- `backups/`: file backup, checksum, dan statistik record.
- `secret_key.txt`: dibuat otomatis oleh `deploy.sh`. **Jangan ditampilkan, disalin, atau di-commit.**

Semua perintah `bash scripts/...` dijalankan dari folder repo di mesin target (runner dengan label `kantin`).

> Catatan: smoke test (`scripts/smoke.py`) membuat satu pesanan nyata bernama `SMOKE <jam>` di setiap deploy,
> rollback, dan restore. Pesanan itu wajar dan tidak perlu dihapus.

---

## 1. Rilis

**Kapan dipakai.** Perubahan di `main` sudah siap dirilis sebagai versi baru.

**Prasyarat**
- PR sudah di-merge ke `main` dan CI hijau.
- File `VERSION` sudah berisi versi baru (mis. `1.1.0`). Tag harus sama dengan `v` + isi `VERSION`;
  kalau tidak, job `test` pada workflow Release gagal di langkah "Tag harus sama dengan file VERSION".
- Runner self-hosted berlabel `kantin` online di mesin target (lihat bagian 5.4).
- Environment `staging` dan `production` ada di GitHub; `production` memakai *required reviewers*.

**Perintah** (di komputer mana pun yang punya akses push):
```bash
git switch main
git pull
cat VERSION                              # mis. 1.1.0
git tag -a v1.1.0 -m "Rilis v1.1.0"      # ganti sesuai isi VERSION
git push origin v1.1.0
```
Push tag `vX.Y.Z` memicu `.github/workflows/release.yml`:

1. `test`: pytest dan pemeriksaan tag = `VERSION`.
2. `build`: build image, push ke GHCR dengan tag versi dan `sha-<7 huruf commit>`, scan Trivy, SBOM,
   dan gerbang keamanan (CRITICAL yang sudah ada perbaikan memblokir rilis).
3. `deploy-staging`: `scripts/deploy.sh staging <image>@sha256:<digest>` lalu smoke test.
4. **Persetujuan environment `production`**: buka run di tab **Actions**, klik **Review deployments**,
   centang `production`, lalu **Approve and deploy**.
5. `deploy-production`: image dengan **digest yang sama** seperti staging, lalu smoke test.

**Verifikasi**
```bash
curl -s http://127.0.0.1:8181/version      # staging
curl -s http://127.0.0.1:8182/version      # production
tail -n 1 ~/kantin-deploy/production/history.jsonl
```
`version` harus sama dengan `VERSION`, `commit` sama dengan commit tag, dan baris riwayat berisi `"result": "success"`.

**Bila gagal**
- `test` merah: baca lognya. Bila pesannya soal tag/`VERSION`, perbaiki `VERSION` lewat PR lalu buat tag baru.
  Tag salah dihapus dengan `git tag -d vX.Y.Z` dan `git push origin :refs/tags/vX.Y.Z`.
- `build` merah: lihat ringkasan run dan artifact `release-evidence-<versi>` (temuan Trivy).
- `deploy-staging` merah: smoke test gagal dan `deploy.sh` sudah rollback sendiri (bagian 5.2). Production belum disentuh.
- Job deploy menunggu lama: kemungkinan runner offline (bagian 5.4).

---

## 2. Rollback versi

**Kapan dipakai.** Versi aktif bermasalah setelah rilis (error atau lambat) dan rilis sebelumnya baik.
Restart image yang sama **bukan** rollback; `rollback.sh` menolaknya.

**Prasyarat**
- Environment tersebut pernah menerima minimal dua deploy yang berhasil (ada `previous.env`).
- Runner online dan Docker berjalan di mesin target.

**Perintah**
- Lewat GitHub: tab **Actions**, workflow **Rollback**, **Run workflow**, pilih `staging` atau `production`
  (production tetap meminta persetujuan environment).
- Atau langsung di mesin target:
```bash
bash scripts/rollback.sh staging
bash scripts/rollback.sh production
```
Skrip men-deploy ulang image dan konfigurasi dari `previous.env` lewat `deploy.sh` (strategi recreate),
sehingga ada smoke test dan downtime tercatat.

**Verifikasi**

Catat dulu isi `previous.env` **sebelum** rollback; itulah tujuan rollback (`IMAGE` dan `FAULT_MODE`):
```bash
cat ~/kantin-deploy/production/previous.env
```
Setelah rollback:
```bash
curl -s http://127.0.0.1:8182/version                    # versi dan fault_mode harus sama dengan tujuan di previous.env
tail -n 1 ~/kantin-deploy/production/history.jsonl       # "result": "success"
```
`version` harus sama dengan versi image di `previous.env`, dan `fault_mode` harus sama dengan `FAULT_MODE` di berkas itu.
Bila rilis sebelumnya memakai image yang sama dengan konfigurasi berbeda (mis. drill `--fault`), versinya tidak berubah
dan yang berubah hanya `fault_mode`. Buka `/dashboard`; setelah kira-kira 20 request status kembali **OK**.

**Bila gagal / perlu diketahui**
- `tidak ada rilis sebelumnya`: baru satu rilis yang pernah dipasang; belum ada tujuan rollback.
- `rilis sebelumnya identik dengan rilis aktif`: itu restart, bukan rollback.
- Smoke test gagal: baca `~/kantin-deploy/<env>/releases/<waktu>/smoke.json`.
- Menjalankan rollback dua kali berturut-turut membawa Anda kembali ke versi yang bermasalah.
- Rollback hanya mengganti image dan konfigurasi. Data tidak dikembalikan; skema database hanya bertambah
  (tidak ada perubahan destruktif), jadi data tetap kompatibel dengan versi lama. Untuk data, gunakan restore (bagian 4).

---

## 3. Backup

**Kapan dipakai.** Sebelum rilis berisiko, sebelum restore, atau secara berkala.

**Prasyarat**
- Environment memiliki rilis aktif (`current.env`) dan container berjalan.

**Perintah**
```bash
bash scripts/backup.sh staging
bash scripts/backup.sh production
```
**Lokasi hasil**, di `~/kantin-deploy/<env>/backups/`:
- `kantin-<env>-<waktu-UTC>.db`: salinan konsisten database (SQLite backup API).
- `kantin-<env>-<waktu-UTC>.db.sha256`: checksum SHA-256 (juga dicetak di akhir output).
- `kantin-<env>-<waktu-UTC>.db.stats.json`: jumlah menu dan pesanan, id pesanan terbesar, dan daftar id.

**Verifikasi**
```bash
cd ~/kantin-deploy/staging/backups
sha256sum -c kantin-staging-<waktu>.db.sha256      # harus: OK
head -c 15 kantin-staging-<waktu>.db               # harus: SQLite format 3
```

**Bila gagal**
- `belum ada rilis aktif di <env>`: lakukan deploy dulu (bagian 1).
- `backup tidak valid`: file tidak berawalan `SQLite format 3`. Cek container (`docker ps`) dan ruang disk, lalu ulangi.
- File backup berisi data pesanan: simpan di luar repo dan jangan di-commit.

---

## 4. Restore

**Kapan dipakai.** Data hilang atau rusak. Latihlah di **staging** dulu; production butuh `--yes-production`.

**Prasyarat**
- File backup (idealnya dengan `.sha256` di sebelahnya) dan rilis aktif yang sedang berjalan.
- Ambil backup baru dari kondisi sekarang sebelum restore, supaya langkah ini bisa dibatalkan.

**Perintah**
```bash
bash scripts/backup.sh staging                                                      # simpan kondisi sekarang
bash scripts/restore.sh staging ~/kantin-deploy/staging/backups/<file>.db
bash scripts/restore.sh production ~/kantin-deploy/production/backups/<file>.db --yes-production
```
Skrip memeriksa SHA-256 (bila ada), mencetak statistik **sebelum** restore, memuat file ke database aktif
(dengan validasi di dalam container), lalu menjalankan smoke test.

**Verifikasi**
- Log berakhir dengan `smoke lolos`.
- Jalankan `bash scripts/backup.sh <env>` lagi dan bandingkan `.stats.json` baru dengan `.stats.json` file
  yang dipulihkan. Selisihnya hanya satu pesanan `SMOKE ...` dari smoke test setelah restore.

**Bila gagal**
- `file tidak ada`: periksa path.
- `checksum backup tidak cocok`: berhenti. File rusak atau berubah; pakai backup lain.
- `restore production butuh --yes-production`: tambahkan flag itu bila memang sengaja.
- `smoke setelah restore gagal`: cek `/ready` dan log (bagian 5.1 dan 5.6).

---

## 5. Troubleshooting

### 5.1 `/ready` mengembalikan 503
`/health` hanya memeriksa proses; `/ready` memeriksa database. Jawaban 503 berisi `"database": "error: <jenis galat>"`.
```bash
docker ps --format '{{.Names}}  {{.Status}}' | grep kantin
docker logs <nama-container> 2>&1 | tail -n 50
docker volume ls | grep kantin
df -h
```
Setelah rilis baru: lakukan rollback (bagian 2). Bila data rusak: restore dari backup (bagian 4).

### 5.2 Smoke test gagal saat deploy (rollback otomatis)
`deploy.sh` menjalankan smoke test (`/ready`, versi, commit, buat dan baca satu pesanan). Bila gagal dan sudah ada rilis
sebelumnya, ia menjalankan kembali `current.env` yang baik, memverifikasi ulang, dan keluar dengan status 1.
Production tidak tersentuh selama staging belum lolos.
```bash
ls -t ~/kantin-deploy/staging/releases | head -n 1             # folder run terbaru
cat ~/kantin-deploy/staging/releases/<waktu>/smoke.json        # lihat "error" dan "checks"
tail -n 3 ~/kantin-deploy/staging/history.jsonl                # "result": "failed"
```
Pada deploy pertama (belum ada rilis sebelumnya) tidak ada tujuan rollback; perbaiki lalu deploy ulang.
`--no-auto-rollback` hanya untuk drill di staging dan ditolak di production.

### 5.3 Alert di `/dashboard`: FIRING atau NO_DATA
Alert dihitung dari 50 request bisnis valid terakhir (status 4xx = input tidak valid, tidak dihitung).
- **NO_DATA**: kurang dari 20 sampel, atau tidak ada request baru lebih dari 60 detik. Bukan kerusakan;
  bangkitkan trafik baca-saja:
  `python3 scripts/bench.py --base-url http://127.0.0.1:8181 --scenario ringkasan -n 100`
- **FIRING**: error rate di atas 5 persen dan/atau P95 di atas 300 ms (alasan tertulis di halaman).
  Ambil `latest_request_id` dari `/metrics.json` dan telusuri di log (bagian 5.6). Cek `fault_mode` di `/version`
  (nilai selain `normal` hanya sah di staging). Bila muncul setelah rilis baru, lakukan rollback (bagian 2).

### 5.4 Runner offline
Gejala: job `deploy-staging`, `deploy-production`, atau `rollback` menunggu lama dengan status
"Waiting for a runner". Job `test` dan `build` tetap jalan karena memakai runner GitHub.
1. Di GitHub: **Settings, Actions, Runners** (perlu hak admin). Runner berlabel `kantin` harus berstatus Idle.
2. Di mesin target, jalankan kembali runner dari folder instalasinya (`./run.sh`, atau servisnya bila terpasang).
3. Pastikan Docker berjalan (`docker ps`), lalu jalankan ulang job yang menunggu (**Re-run jobs**).

### 5.5 Port 8181 atau 8182 terpakai
Gejala: `compose-up.log` memuat galat bind atau "address already in use".
```bash
ss -ltnp | grep -E ':(8181|8182)'
docker ps --format '{{.Names}}  {{.Ports}}' | grep kantin
```
Hentikan proses lain yang memakai port itu. Jangan mengubah port tanpa mengubah `deploy/<env>.env`.

### 5.6 Mencari satu request di log JSON lewat `request_id`
Setiap respons membawa header `X-Request-ID`, dan setiap baris log JSON memuat `request_id` yang sama.
```bash
curl -i http://127.0.0.1:8181/api/ringkasan | grep -i x-request-id
docker ps --format '{{.Names}}' | grep kantin
docker logs <nama-container> 2>&1 | grep <request_id>
```
Hasilnya satu baris `event: request` (metode, rute, status, `duration_ms`) dan span `db.*` yang saling terhubung lewat
`span_id` dan `parent_span_id`.

---

## Keamanan dokumen ini
Dokumen ini tidak memuat secret atau token. Nilai rahasia hanya ada di `~/kantin-deploy/<env>/secret_key.txt`
(dipasang ke container sebagai Docker secret hanya-baca) dan di token otomatis GitHub Actions.
