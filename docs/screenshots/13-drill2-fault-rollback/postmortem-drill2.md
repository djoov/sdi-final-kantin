# Postmortem Drill 2: fault 503 di staging (SIMULASI)

- **Tanggal:** 2026-12-14 (semua jam dalam UTC)
- **Environment:** staging (`kantin-staging`, port 8181). Production tidak terdampak.
- **Jenis:** drill terkontrol. Fault sengaja diinjeksi dengan `FAULT_MODE=error`.
- **Pelaksana:** djoov (dibantu skrip `drill2.sh` di mesin target laptop-wsl)
- **Status:** selesai, layanan pulih

## Ringkasan
Rilis staging `20261214T140932Z` memakai image v1.1.0 yang sama (digest `sha256:9f32e478…5c011`), tetapi
konfigurasinya `FAULT_MODE=error`. Semua route bisnis (`/`, `/api/menu`, `/api/pesanan`, `/api/ringkasan`)
menjawab **503**, sedangkan `/health`, `/ready` dan `/version` tetap sehat. Smoke test pipeline gagal di
pemeriksaan `menu_available`. Rilis sengaja dibiarkan aktif (`--no-auto-rollback`) untuk latihan diagnosis.
Alert berubah menjadi FIRING setelah traffic masuk. Layanan dipulihkan dengan `scripts/rollback.sh staging`
ke rilis baik sebelumnya.

## Dampak
- Request bisnis di staging gagal 503 selama sekitar **32 detik**: 14:10:26 (container rusak mulai melayani) sampai
  14:10:58 (container hasil rollback sehat). Selama recreate rollback ada downtime tambahan 2,6 s.
- Traffic uji: 30 dari 30 request `GET /api/ringkasan` gagal (error rate 100%).
- Tidak ada data yang hilang. Database sehat sepanjang insiden (`/ready` = ok), dan pesanan lama tetap ada.

## Kronologi
| Jam (UTC) | Kejadian |
|---|---|
| 14:09:12 | Baseline: staging v1.1.0 normal, 30 request OK, alert **OK** (sebelumnya NO_DATA karena tidak ada traffic > 60 s) |
| 14:09:32 | Injeksi fault: `deploy.sh staging <digest v1.1.0> --fault error --no-auto-rollback` |
| 14:10:26 | Container rilis rusak mulai melayani (akhir outage recreate) → **awal dampak** |
| 14:10:28 | Smoke test pipeline **gagal** (`menu_available` 503). Rilis dibiarkan aktif (drill) |
| 14:10:41 | Traffic pengguna: 30/30 gagal 503. `/metrics.json` → **ALERT FIRING** ("error rate di atas batas") → **terdeteksi** |
| 14:10:41 | Log: baris `"level": "ERROR"` dengan `status 503`. Jejak satu `request_id` menunjukkan span `http.request` berstatus ERROR |
| 14:10:44 | Diagnosis selesai: `/ready` ok, `/version` menunjukkan `fault_mode=error`, `diff previous.env current.env` hanya berbeda di `FAULT_MODE` |
| 14:10:51 | **Rollback mulai**: `scripts/rollback.sh staging` |
| 14:10:58 | Container hasil rollback sehat (downtime recreate 2,6 s) → **akhir dampak** |
| 14:11:04 | Rollback selesai, smoke test lulus (termasuk transaksi buat + baca pesanan) |
| 14:11:05 | Transaksi pemulihan `#8 Drill2 Pemulihan` berhasil, 30/30 request OK, alert kembali **OK** → **pulih** |

## Angka
| Ukuran | Nilai |
|---|---|
| Waktu deteksi (awal dampak → FIRING) | 15 s |
| Waktu diagnosis (FIRING → akar masalah) | 3 s |
| Waktu pemulihan (FIRING → pulih terverifikasi) | 24 s |
| Durasi dampak total | ≈ 32 s (+ 2,6 s downtime recreate) |

Angka ini didapat dari drill yang dijalankan dengan skrip dan operatornya sudah tahu fault-nya. Pada
insiden nyata, waktu deteksi bergantung pada datangnya traffic, dan diagnosis butuh waktu manusia. Waktunya
akan lebih lama.

## Akar masalah
Konfigurasi rilis (`FAULT_MODE=error`) membuat semua route bisnis menjawab 503. Image, kode dan database tidak
bermasalah. Buktinya: `diff previous.env current.env` hanya berbeda di baris `FAULT_MODE`.

## Apa yang berjalan baik
- Smoke test pipeline langsung menangkap kegagalan dua detik setelah rilis aktif.
- Alert membedakan NO_DATA (sampel < 20 / traffic basi) dari FIRING, jadi kondisi tanpa data tidak dianggap sehat.
- Log JSON dengan `request_id` dan span memudahkan menelusuri satu request yang gagal.
- `/ready` dan `/version` tetap bisa diakses saat fault, sehingga bisa dipakai untuk menyingkirkan
  kemungkinan database bermasalah atau salah versi.
- Rollback memakai `deploy.sh` yang sama, jadi ada smoke test dan pencatatan downtime otomatis.

## Yang perlu diperbaiki / tindak lanjut
1. **`previous.env` setelah rollback menunjuk ke rilis rusak.** Setelah rollback, `previous.env` berisi
   `FAULT_MODE=error`. Kalau `rollback.sh` dijalankan sekali lagi, rilis rusak akan dipasang ulang. Smoke test
   memang akan gagal dan rollback otomatis akan mengembalikannya, tetapi tetap ada gangguan sesaat. Usulan:
   `deploy.sh` hanya menyimpan rilis yang lulus smoke test ke `previous.env`, atau runbook mencatat bahwa
   rollback berikutnya harus memakai `deploy.sh` dengan digest yang jelas.
2. **Downtime recreate rilis rusak 35 s**, jauh di atas rilis lain (2,6–6,4 s). Container lambat siap di
   laptop saat itu, dan penyebab pastinya belum diketahui. Perlu diamati lagi saat eksperimen kinerja.
3. Deteksi bergantung pada traffic. Tanpa traffic, alert akan NO_DATA, bukan FIRING. Smoke test pasca-deploy
   menutup celah ini untuk rilis baru.

## Bukti
Screenshot `01`–`10` dan `log-drill2.txt` di folder ini.
