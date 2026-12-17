# Bukti screenshot per tahap

Screenshot halaman GitHub diambil dalam keadaan tidak login (repo publik). Log CI di GitHub hanya terlihat bila login, jadi isi log pytest diambil lewat `gh run view --log` lalu ditampilkan ulang (file `*-ci-log-pytest-*`).

## 01-v1.0.0-awal (commit `27e9cd8`)
| File | Isi |
|---|---|
| 01-repo-github | Isi repo pada commit awal |
| 02-commit-awal-v1.0.0 | Commit pertama: aplikasi, tes, container, skrip deploy, workflow |
| 03-ci-lulus-commit-awal | Run CI #1 lulus |
| 04-ci-langkah-job-lulus | Langkah job `test` (install, cek sintaks, pytest) |
| 05-ci-log-pytest-23-passed | Log pytest CI: 23 passed |

## 02-v1.1.0-pengembangan (filter status pesanan)
| File | Isi |
|---|---|
| 01–03b | PR #1 backend filter (djoov): deskripsi, perubahan file, CI 30 passed |
| 04 | Issue #2 tugas frontend untuk Masdani |
| 05–07b | PR #3 UI filter (Masdani): review approve, perubahan file, CI 32 passed |
| 08 | Riwayat commit `main` |
| 09 | Daftar run Actions, semua lulus |
| 10 | Daftar PR (merged) |
| 11 | Issue #4 lanjutan: filter hilang setelah Tandai siap |
| 12–13 | PR #5 perbaikan filter (Masdani, `Fixes #4`): deskripsi dan perubahan file |

## 04-rilis-infrastruktur
Halaman pengaturan GitHub hanya bisa dibuka admin yang login, jadi konfigurasinya ditampilkan dari output `gh api`.

| File | Isi |
|---|---|
| 01-environment-staging-production | Environment `staging` (tanpa approval) dan `production` (wajib approval djoov) |
| 02-runner-wsl-online | Self-hosted runner `laptop-wsl` (label `kantin`) online |

## 05-rilis-v1.0.0 (tag `v1.0.0` → commit `27e9cd8`, run 49260539352)
Digest: `ghcr.io/djoov/sdi-final-kantin@sha256:cb65c44590819fb85158ab472ac4d651500b3d4bbabf94cf1040c6f71515c8a7`

| File | Isi |
|---|---|
| 01 | Run Release: test → build → deploy-staging lulus, production menunggu approval |
| 02 | Tag image `1.0.0` dan `sha-27e9cd8`, digest, gate Trivy (0 CRITICAL), artefak bukti |
| 03 | Log deploy-staging otomatis di runner laptop-wsl |
| 04 | Smoke test (ready, versi, commit, transaksi buat+baca pesanan) dan downtime recreate 3,7 s |
| 05–06 | Staging berjalan: menu (badge STAGING) dan `/version` 1.0.0 commit 27e9cd8 |
| 07 | Paket GHCR dengan tag `sha-27e9cd8` dan `1.0.0` |
| 08 | Run Release selesai: keempat job lulus |
| 09 | Log deploy-production (digest sama, downtime 3,3 s) dan catatan approval djoov |
| 10 | Staging vs production: digest sama; port, volume, secret terpisah; container non-root, read-only, cap_drop ALL |
| 11–12 | Production berjalan: menu (badge PRODUCTION) dan `/version` 1.0.0 commit 27e9cd8 |

## 06-pembagian-tugas
| File | Isi |
|---|---|
| 01 | Issue #6–#10 untuk Masdani (rilis v1.1.0, drill pipeline gagal, benchmark, uji README, runbook + diagram) |
| 02 | Isi issue #7 drill pipeline gagal |

## 07-drill4-data-persisten (staging, 2026-12-14 10:38 UTC)
| File | Isi |
|---|---|
| 01 | Sebelum: pesanan #1–#4 (3 pesanan `Drill4 ...` baru dibuat) |
| 02 | Sesudah `docker compose up --force-recreate`: pesanan tetap sama |
| 03 + log-drill4.txt | Container ID berganti `94154febc939` → `5526316fb90f`, volume `kantin-staging_data` sama (dibuat 10:03:32), semua `GET /api/pesanan/{id}` = 200, recreate 8,34 s |

## 08-drill3-backup-restore (staging, 2026-12-14 10:38–10:39 UTC)
| File | Isi |
|---|---|
| 01 | Sebelum dihapus: pesanan #3 `Drill4 Budi` ada |
| 02–03 | SIMULASI hapus #3: hilang dari daftar, API 404 |
| 04–05 | Sesudah restore: #3 kembali, API 200 |
| 06 + log-drill3.txt | Backup + SHA-256, hapus, kontrol (drill-hapus ditolak di production), verifikasi checksum, restore, smoke lolos. Pesanan #5 adalah transaksi smoke test pasca-restore. |

## 09-drill1-pipeline-gagal (dikerjakan Masdani, issue #7, 2026-12-14 10:46–10:57 UTC)
| File | Isi |
|---|---|
| 01 | PR #11 draft `[DRILL] Pipeline gagal`, commit `5234042` bertanda ✗ |
| 02 + 04 | Run CI 49268813645 untuk PR: `1 failed, 34 passed` |
| 03 | Run Release 49270330066 untuk tag `v1.0.1-drill`: `test` gagal, `build` / `deploy-staging` / `deploy-production` skipped |
| 05 + log-release-test.txt | Log job `test`: `assert 30000 == 0`, exit code 1 |
| 06 + status-versi.txt | Staging dan production tetap `1.0.0` commit `27e9cd8` (dicek 12:02 UTC) |
| 07 | PR #11 ditutup tanpa merge (12:04 UTC); branch dan tag `v1.0.1-drill` dibiarkan sebagai bukti |
| 08 | Issue #7 ditutup Masdani (12:43 UTC): 4 kriteria tercentang, komentar konfirmasi djoov + kronologi dan penjelasan dari Masdani |

## 10-rilis-v1.1.0 (tag `v1.1.0` → commit `051f5a1`, run 49295161344)
Digest: `ghcr.io/djoov/sdi-final-kantin@sha256:9f32e478271edd9f619ad87f1ae0405a2e8db7675ebcf3dc4294c9d3aaa5c011`

| File | Isi |
|---|---|
| 01 | PR #12 `Siapkan rilis v1.1.0` (Masdani, Closes #6), CI hijau |
| 02 | Perubahan: `VERSION` 1.1.0, `CHANGELOG.md` baru, baris Status README |
| 03 | Run Release 49295161344 (tag `v1.1.0` → merge commit `051f5a1`): test → build → deploy-staging lulus, production menunggu approval |
| 04 | Tag image `1.1.0` dan `sha-051f5a1`, digest `sha256:9f32e478…5c011`, gate Trivy (0 CRITICAL), artefak bukti |
| 05 | Log deploy-staging otomatis: container di-recreate dari v1.0.0 ke v1.1.0 |
| 06 | Smoke test lulus, downtime recreate 6,4 s, `previous.env` = digest v1.0.0 (target rollback), data lama #1–#5 tetap ada (#6 = transaksi smoke) |
| 07–08 | Staging v1.1.0: tab filter Semua/Diproses/Siap, `/version` 1.1.0 commit 051f5a1 |
| 09 | Paket GHCR: `sha-051f5a1`/`1.1.0` dan `sha-27e9cd8`/`1.0.0` |
| 10 | Run Release selesai: keempat job lulus |
| 11 | Log deploy-production (digest sama, downtime 3,2 s) dan approval djoov |
| 12 | Staging vs production: digest sama, `previous.env` = v1.0.0, data production tetap ada, container non-root/read-only, riwayat rilis |
| 13–14 | Production v1.1.0: halaman Pesanan dengan tab filter, `/version` 1.1.0 commit 051f5a1 |

## 11-pr13-benchmark (Masdani, issue #8)
| File | Isi |
|---|---|
| 01 | PR #13 `scripts/bench.py` dengan contoh output dari server lokal |
| 02 | Uji djoov: 36 tes lulus; bench ke staging v1.1.0 (100 ok, P95 33,4 ms, exit 0); server mati → exit 1 |

## 12-pr14-readme (Masdani, issue #9)
| File | Isi |
|---|---|
| 01 | PR #14: daftar masalah README lama, lingkungan uji Masdani (Windows 11, Python 3.12.6, PowerShell 5.1), screenshot badge LOCAL |
| 02 + log-uji-container.txt | Uji djoov bagian container dari clone baru di WSL (Docker 29.5.2): build OK, `/version` 1.1.0 local, 3 layar 200, tanpa build-arg → `dev` |

## 13-drill2-fault-rollback (staging, 2026-12-14 14:09–14:11 UTC)
Postmortem lengkap: [postmortem-drill2.md](13-drill2-fault-rollback/postmortem-drill2.md). Log: `log-drill2.txt`.

| File | Isi |
|---|---|
| 01 | Baseline: dashboard staging v1.1.0 alert OK (sebelumnya NO_DATA karena tidak ada traffic > 60 s) |
| 02 | Setelah injeksi fault: alert NO_DATA (sampel < 20, container baru) |
| 03 | Halaman Menu menjawab 503 "SIMULASI fault terkontrol" |
| 04 | Alert **FIRING**: error rate 100%, 32/32 gagal |
| 05–06 | Pulih: alert OK, transaksi pemulihan #8 di daftar pesanan |
| 07 | Log injeksi: `deploy.sh --fault error --no-auto-rollback`, smoke gagal, rilis dibiarkan aktif |
| 08 | Traffic 30/30 gagal, FIRING, log ERROR 503, jejak satu `request_id` (span http.request ERROR) |
| 09 | Diagnosis: `/ready` ok, `/version` fault_mode=error, `diff previous.env current.env`, smoke.json gagal di `menu_available` |
| 10 | `rollback.sh staging` → smoke lulus, transaksi pemulihan, alert OK |

## 14-pr15-runbook-arsitektur (Masdani, issue #10)
| File | Isi |
|---|---|
| 01 | PR #15: `docs/runbook.md`, `docs/arsitektur.md`, tautan di README |
| 02–03 | Diagram 1 (Mermaid, tampil di GitHub): alur PR/CI dan tag → Release → GHCR → mesin target |
| 04 | Diagram 2: mesin target, project Compose staging/production, folder state |
| 05 | Diagram 3: isi aplikasi (gunicorn, Flask, blueprint bisnis/ops, SQLite, telemetri) |
| 06–07 | Review djoov (request changes: `fault_mode` runtime, verifikasi rollback) dan perbaikan Masdani commit `1b9a799` |

## 15-pemulihan-setelah-restart (2026-12-15 02:43–02:44 UTC)
| File | Isi |
|---|---|
| 01 + log-pemulihan.txt | Gejala setelah laptop restart: kedua container Exited (127), bind mount secret Docker Desktop hilang. Dipulihkan dengan recreate dari `current.env` (≈7 s per environment) |
| 02 | Staging v1.1.0: pesanan #1–#8 tetap ada |
| 03 | Production v1.1.0: pesanan #1–#2 tetap ada |

## 16-eksperimen-kinerja (staging, baseline v1.1.0 vs sesudah v1.1.1, 2026-12-15)
Hasil lengkap dan analisis: [hasil-eksperimen.md](16-eksperimen-kinerja/hasil-eksperimen.md). Data mentah: `baseline.jsonl`, `sesudah.jsonl`.

| File | Isi |
|---|---|
| 01 + log-baseline.txt | Baseline v1.1.0: 3 run × 100 request per skenario + span server (`db.insert_pesanan` ±96% waktu POST) |
| 02 + log-sesudah.txt | Sesudah v1.1.1 (`synchronous=NORMAL`, PR #16): metode dan data awal sama |
| 03 + perbandingan.txt | Ringkasan: `pesan` throughput +81%, P95 117,7 → 38,8 ms; `ringkasan` (kontrol) tetap |
| 04 | Run Release v1.1.1 (49459690692): test, build, deploy-staging lulus; production menunggu approval |
| 05 | Staging `/version` 1.1.1 commit d37d0c0 |

## 17-ui-polish-v1.2 (branch `ui/polish-v1.2`, belum dirilis)
Perbandingan tampilan sebelum dan sesudah penghalusan UI/UX, desktop 1366 px dan ponsel 390 px, data contoh lokal.

| File | Isi |
|---|---|
| `sebelum-*` | Tampilan v1.1.1: di ponsel tabel Pesanan terpotong (status dan tombol Tandai siap di luar layar), Dashboard tidak ada di navigasi, P95 tampil "12.464" |
| `sesudah-menu-*` | Menu dikelompokkan Makanan/Minuman, harga rata kanan, label Habis kontras cukup, form pemesan di bilah bawah |
| `sesudah-pesanan-*` | Tombol aksi sekunder; di ponsel tiap pesanan menjadi kartu dengan status dan tombol selalu terlihat |
| `sesudah-ringkasan-*` | Satu panel rekap + proporsi siap/diproses, tabel menu terlaris berperingkat |
| `sesudah-dashboard-*` | Panel status alert dengan alasan, metrik dikelompokkan per window / sejak start, angka format Indonesia (20,6 ms) |
| `sesudah-error404-*` | Halaman error berbahasa Indonesia dengan judul per kode |

## 18-posisi-awal-demo (2026-12-15 06:12–06:13 UTC)
Langkah 4.3 Panduan Demo: staging dan production dikembalikan ke artefak v1.0.0 (digest `sha256:cb65c445…c8a7`) lewat `deploy.sh`, setelah run v1.1.1 tuntas.

| File | Isi |
|---|---|
| 01 + log-posisi-awal.txt | Sebelum: keduanya v1.1.1. Deploy v1.0.0 ke staging (downtime 2,6 s) dan production (2,2 s), smoke lolos; `previous.env` = v1.1.1 |
| 02–03 | Halaman Pesanan v1.0.0 (tanpa tab filter); data lama tetap ada |

## 19-test-main (2026-12-17, origin/main commit `c66d01d`)
| File | Isi |
|---|---|
| 01 + log-pytest-main.txt | `python -m pytest -v`: 37 passed (transaksi sukses, input tidak valid, aturan bisnis, observability, filter UI, SQLite WAL, benchmark) |

## 03-aplikasi-main-bc42fd0 (server lokal, data contoh)
| File | Isi |
|---|---|
| 01-menu | Layar 1: pilih menu (Soto Ayam habis → nonaktif) |
| 02–04 | Layar 2: daftar pesanan dengan tab Semua / Diproses / Siap |
| 05 | `GET /api/pesanan?status=siap` |
| 06 | Status tidak dikenal → 400 |
| 07-ringkasan | Layar 3: ringkasan pesanan |
| 08-dashboard-metrik | Dashboard; NO_DATA karena sampel < 20 (aturan alert) |
| 09-version | `/version` menampilkan versi dan commit |
