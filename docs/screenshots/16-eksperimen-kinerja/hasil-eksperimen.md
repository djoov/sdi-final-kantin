# Eksperimen kinerja: baseline v1.1.0 vs sesudah perbaikan v1.1.1

## Kondisi (sama untuk kedua pengukuran)
| | Nilai |
|---|---|
| Environment | staging (`kantin-staging`, `127.0.0.1:8181`) |
| Mesin | laptop, WSL2 Ubuntu 26.04 (kernel 6.6), 4 CPU, RAM 3,8 GB, Docker Desktop 29.5.2 |
| Container | gunicorn 1 worker × 4 thread, non-root, read-only |
| Data awal | restore ke backup yang sama sebelum setiap run (`kantin-staging-20261215T035326Z.db`, 8 pesanan, SHA-256 `8b9fdce9…e423`) |
| Beban | `scripts/bench.py`, 100 request valid, concurrency 4, dijalankan dari host yang sama (WSL) |
| Pemanasan | 20 request `ringkasan` sebelum setiap run, tidak dihitung |
| Ulangan | 3 run per skenario. Yang dilaporkan adalah median, angka per run ada di `baseline.jsonl` dan `sesudah.jsonl` |
| P95 | nearest rank `ceil(0.95·n)`, sama dengan dashboard. Status 4xx dihitung terpisah (tidak ada di eksperimen ini) |
| CPU | selisih `usage_usec` di `cpu.stat` cgroup container sebelum dan sesudah run, dibaca lewat satu shell `docker exec` yang tetap terbuka (overhead ±0,25 ms per baca) |
| RAM | `memory.current` cgroup setelah run, dan `memory.peak` sejak container start |

| | Baseline | Sesudah |
|---|---|---|
| Versi / commit | 1.1.0 / `051f5a1` | 1.1.1 / `d37d0c0` |
| Digest | `sha256:9f32e478…5c011` | `sha256:669b9c2c…111c9` |
| Waktu ukur (UTC) | 2026-12-15 03:54–03:55 | 2026-12-15 04:05–04:06 |

## Perbaikan
Span server baseline menunjukkan `db.insert_pesanan` memakan 32,9 ms dari 34,3 ms per `POST /api/pesanan`
(sekitar 96%), dengan P95 112 ms dan maksimum 839 ms. SQLite berjalan dengan `journal_mode=WAL` tetapi
`synchronous=FULL`, sehingga setiap commit melakukan fsync. Perbaikannya satu baris di `app/db.py`:
`PRAGMA synchronous = NORMAL` (PR #16, rilis v1.1.1).

## Hasil (median 3 run × 100 request)
### Skenario `pesan`: `POST /api/pesanan` (target perbaikan)
| Ukuran | Baseline v1.1.0 | Sesudah v1.1.1 | Perubahan |
|---|---|---|---|
| Throughput | 104,2 req/s | 188,7 req/s | **+81%** |
| P50 | 19,66 ms | 19,20 ms | ±0 |
| **P95** | **117,70 ms** | **38,83 ms** | **−67%** |
| Error rate (5xx) | 0% (0/300) | 0% (0/300) | sama |
| CPU per request | 3,71 ms | 4,59 ms | +24% (lihat catatan) |
| Pemakaian CPU selama run (% satu core, median) | 37,8% | 88,2% | naik |
| Span `db.insert_pesanan` rata-rata / P95 | 32,9 / 112,4 ms | 6,5 / 19,7 ms | −80% / −82% |

### Skenario `ringkasan`: `GET /api/ringkasan` (kontrol, tidak menulis ke DB)
| Ukuran | Baseline v1.1.0 | Sesudah v1.1.1 | Perubahan |
|---|---|---|---|
| Throughput | 275,5 req/s | 278,2 req/s | +1% |
| P50 | 13,91 ms | 13,75 ms | ±0 |
| P95 | 19,95 ms | 20,62 ms | +3% |
| Error rate | 0% | 0% | sama |
| CPU per request | 4,49 ms | 4,05 ms | −10% |

### RAM container
| | Baseline | Sesudah |
|---|---|---|
| `memory.current` setelah run (median) | 74,4 MB | 43,6 MB |
| `memory.peak` sejak start | 109,9 MB | 79,9 MB |

## Analisis
- Perbaikan tepat sasaran. Endpoint tulis membaik besar (P95 turun dua pertiga, throughput hampir dua
  kali lipat), sedangkan endpoint baca yang tidak tersentuh perubahan (kontrol) hampir sama persis.
  Artinya selisih di skenario `pesan` memang berasal dari perubahan `synchronous`, bukan dari mesin yang
  sedang lebih ringan.
- P50 tidak berubah, yang berubah adalah ekor distribusi (P95). Sebelum perbaikan, fsync membuat sebagian
  request menunggu lama di belakang commit request lain.
- CPU per request skenario `pesan` naik 24%. Waktu tunggu I/O berkurang, sehingga lebih banyak request
  diproses paralel dan lebih banyak waktu dihabiskan di CPU (thread Python saling berebut GIL). Ini
  terlihat juga di span `db.get_menu` yang naik dari 0,4 ms ke 3,8 ms. Pemakaian CPU selama run naik dari
  ±38% menjadi ±88% satu core. Dengan 1 worker Python, CPU kini mendekati batasnya. Bottleneck berpindah dari
  disk (fsync) ke CPU, dan langkah berikutnya bila beban naik adalah menambah worker (dengan catatan
  metrics in-memory harus digabung antar worker).
- **Perbedaan RAM tidak bisa diatribusikan ke perbaikan.** Container baseline sudah berjalan sejak 02:44
  (setelah pemulihan restart), sedangkan container v1.1.1 baru dibuat 04:05 saat deploy. Angka RAM
  dicantumkan sebagai gambaran ukuran (sekitar 45–75 MB, puncak di bawah 110 MB), bukan sebagai hasil perbaikan.
- Pada salah satu run di sebagian besar kelompok, CPU per request melonjak (sekitar 7–8,6 ms). Lonjakan ini muncul di
  baseline maupun sesudah, sehingga diduga berasal dari aktivitas latar di mesin, bukan dari aplikasi.
  Karena itu dipakai median.
- **Trade-off:** dengan `synchronous=NORMAL` pada WAL, database tidak bisa korup, tetapi transaksi yang
  baru di-commit bisa hilang bila mesin mati mendadak sebelum checkpoint. Crash proses aplikasi tidak
  menghilangkan data. Untuk kantin, risiko ini diterima. Backup berkala (`scripts/backup.sh`) tetap menjadi
  perlindungan utama.

## Build, image, storage, biaya
| Ukuran | Nilai |
|---|---|
| Durasi job Release v1.1.1 | test 11 s, build 64 s, deploy-staging 45 s |
| Langkah di job build v1.1.1 | build dan push image 12 s, scan Trivy + SBOM 23 s |
| Job build v1.0.0 / v1.1.0 / v1.1.1 | 55 s / 65 s / 64 s |
| Ukuran image | 45,6 MB terkompresi di GHCR (10 layer), 188 MB setelah diekstrak di mesin |
| Downtime recreate saat deploy v1.1.1 ke staging | 2,4 s (`compose up` 7,9 s) |
| Storage data | volume `kantin-staging_data` dan `kantin-prod_data` masing-masing ±24 KB (`kantin.db`) |
| Storage operasional | backup staging 68 KB, folder `releases/` staging 104 KB, production 44 KB |
| Biaya langsung | Rp0: laptop sendiri sebagai mesin target dan runner self-hosted; GitHub Actions (runner GitHub) dan GHCR gratis untuk repositori publik |
| Biaya tidak langsung | listrik laptop selama demo. Rumus: daya laptop (W) × jam nyala ÷ 1000 × tarif listrik per kWh. Isi dengan daya dan tarif yang berlaku. |

## Bukti
`01-baseline-staging-v1.1.0.png`, `log-baseline.txt`, `baseline.jsonl`, `02-sesudah-staging-v1.1.1.png`,
`log-sesudah.txt`, `sesudah.jsonl`, `03-perbandingan.png`, PR #16, run Release 49459690692.
