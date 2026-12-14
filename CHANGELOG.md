# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id-ID/1.1.0/) dan versi semantik.
Tag rilis harus sama dengan isi file `VERSION` (`v` + isi `VERSION`), kalau tidak job `test` pada workflow Release gagal.

## [1.1.0] - 2026-12-14

### Ditambahkan
- Filter status pesanan di API: `GET /api/pesanan?status=diproses|siap`. Status lain dijawab 400. Respons memuat tambahan field `filter` dan `jumlah` (PR #1).
- Tab filter **Semua / Diproses / Siap** dengan jumlah per status di halaman Pesanan, dan pesan khusus bila hasil filter kosong (PR #3).

### Diperbaiki
- Padding vertikal `main` yang tertimpa kelas `.wrap`, sehingga konten menempel ke header dan footer (PR #3).
- Filter status tetap aktif setelah menekan **Tandai siap**, termasuk saat tindakan gagal (409/404) (PR #5).

### Catatan rilis
- Tidak ada perubahan skema database (hanya tambahan query dan tampilan), jadi rollback ke v1.0.0 aman.

## [1.0.0] - 2026-12-14

### Ditambahkan
- Pemesanan kantin: lihat menu dan buat pesanan (nama pemesan, menu, jumlah 1-10); menu yang habis ditolak (422).
- Ubah status pesanan `diproses` menjadi `siap` (sekali; pengulangan ditolak 409).
- Ringkasan: jumlah per status, total porsi, nilai pesanan, menu terlaris.
- Observability: `/health`, `/ready`, `/version`, `/metrics.json`, `/dashboard`, log JSON per baris dengan `request_id`, dan span sederhana.
- Pipeline rilis GitHub Actions: tes, build image ke GHCR (tag dan digest), deploy otomatis ke staging dengan smoke test, persetujuan, promosi digest yang sama ke production, serta rollback.
