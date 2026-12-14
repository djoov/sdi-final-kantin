# Arsitektur — Kantin Kampus

Tiga sudut pandang: alur GitHub dari kode sampai production, mesin target tempat staging dan production berjalan,
dan isi aplikasi. Prosedur operasional ada di [runbook.md](runbook.md).

## 1. Alur GitHub: dari kode sampai production

Push dan pull request hanya menjalankan CI (di runner GitHub). Tag `vX.Y.Z` menjalankan workflow Release.
Image dirujuk lewat **digest** (`@sha256:...`), dan production memakai digest yang sama dengan yang lolos di staging.

```mermaid
flowchart TB
  dev["Developer"] -->|"push / pull request"| repo[("Repo GitHub")]
  dev -->|"git tag vX.Y.Z"| repo
  repo --> ci["CI: compileall + pytest (ubuntu-latest)"]
  repo --> t

  subgraph rel["Workflow Release"]
    t["1. test: pytest + tag = VERSION"] --> b["2. build: push image + Trivy + SBOM"]
    b --> ds["3. deploy-staging + smoke test"]
    ds --> ap{{"4. approval environment production"}}
    ap --> dp["5. deploy-production (digest sama) + smoke test"]
  end

  b -->|"tag versi + sha-xxxxxxx, digest"| ghcr[("GHCR")]
  ghcr -->|"docker pull image@sha256"| mesin["Mesin target: runner self-hosted berlabel kantin"]
  ds -.-> mesin
  dp -.-> mesin
  rb["workflow Rollback (manual)"] -.-> mesin
```

Bila `test` gagal, `build` dan kedua job deploy tidak berjalan (`needs:`), sehingga tidak ada image dan tidak ada digest
yang bisa di-deploy.

## 2. Mesin target: staging dan production demo

Satu mesin (runner `laptop-wsl`, label `kantin`) menjalankan dua proyek Compose yang terpisah.
Nama proyek yang berbeda membuat volume data berbeda, sehingga staging dan production tidak berbagi data.

```mermaid
flowchart TB
  ghcr[("GHCR")] -->|"docker pull image@sha256"| runner

  subgraph mesin["Mesin target: runner laptop-wsl (label kantin)"]
    runner["GitHub self-hosted runner"]
    state["~/kantin-deploy/ENV/ : current.env, previous.env, history.jsonl, releases/, backups/, secret_key.txt"]

    subgraph stg["Compose project kantin-staging"]
      appS["app :8000 diterbitkan ke 127.0.0.1:8181"] --- volS[("volume kantin-staging_data")]
    end

    subgraph prd["Compose project kantin-prod"]
      appP["app :8000 diterbitkan ke 127.0.0.1:8182"] --- volP[("volume kantin-prod_data")]
    end
  end

  runner -->|"scripts/deploy.sh staging"| stg
  runner -->|"scripts/deploy.sh production"| prd
  runner --- state
```

| | staging | production demo |
|---|---|---|
| Project Compose | `kantin-staging` | `kantin-prod` |
| Port host | `127.0.0.1:8181` | `127.0.0.1:8182` |
| Volume | `kantin-staging_data` | `kantin-prod_data` |
| Secret | `~/kantin-deploy/staging/secret_key.txt` | `~/kantin-deploy/production/secret_key.txt` |
| Fault terkontrol | boleh | ditolak |

Container berjalan sebagai user non-root, dengan filesystem hanya-baca, `cap_drop: ALL`, `no-new-privileges`, dan
`/tmp` berupa tmpfs. Secret dipasang sebagai Docker secret hanya-baca; nilainya tidak ada di repo.

## 3. Di dalam aplikasi

```mermaid
flowchart LR
  user["Browser / klien API"] --> g["gunicorn (1 worker, 4 thread)"]
  g --> f["Flask app"]
  f --> bis["Blueprint bisnis: halaman dan /api/..."]
  f --> ops["Blueprint ops: /health /ready /version /metrics.json /dashboard"]
  bis --> db[("SQLite /data/kantin.db")]
  ops -->|"/ready: ping database"| db
  bis --> tel["Telemetri: log JSON + request_id + span + Metrics (50 request valid terakhir)"]
  ops -->|"/metrics.json"| tel
```

- `/health`: proses hidup (tidak memeriksa database). `/ready`: database dapat dibuka dan di-query (503 bila tidak).
- `/version`: versi, commit, dan waktu build (ditanam saat build), environment, serta `fault_mode` (konfigurasi runtime dari rilis, bukan dari image).
- `/metrics.json` dan `/dashboard`: success rate, P95 (nearest rank), dan status alert OK / FIRING / NO_DATA.
- Setiap respons membawa header `X-Request-ID`; setiap baris log JSON memuat `request_id` yang sama, dan span `db.*`
  terhubung ke span `http.request` lewat `parent_span_id`.
- Skema database hanya bertambah (tidak ada perubahan destruktif), sehingga rollback versi aman.
