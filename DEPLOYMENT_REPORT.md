# AutoVision AI — Production Deployment Preparation Report (Phase 7)

**Date:** December 1, 2026  
**Branch:** `improvement/v2`  
**Status:** Deployment Preparation Complete — Awaiting User Approval to Publish  

---

## 1. Recommended Hosting Architecture & Cost

- **Recommended Architecture:** **Vercel (Frontend SPA)** + **Hugging Face Docker Spaces `cpu-basic` (Backend API)**
- **Expected Monthly Cost:** **$0.00 / month**

### Hosting Comparison Matrix (Verified Official Specs)

| Feature | Hugging Face Spaces (`cpu-basic`) | Render (`Free` / `Starter`) | Railway (`Free` / `Hobby`) | Vercel (`Hobby` Frontend) |
| :--- | :--- | :--- | :--- | :--- |
| **Role** | Backend (Docker) | Backend (Python/Docker) | Backend (Docker) | Frontend (React/Vite) |
| **Monthly Cost** | **$0 / month** | $0 (Free) / $7 (Starter) | $0 ($1 credit) / $5+ (Hobby) | **$0 / month** |
| **RAM** | **16 GB** | **512 MB** (OOM risk!) | 512 MB (Free) / metered (Hobby) | N/A (Static CDN) |
| **CPU** | **2 vCPU** | 0.1 vCPU (Free) / 0.5 vCPU | 1 vCPU (Free) / metered | Edge CDN |
| **Docker Support** | **Native Docker SDK** | Yes | Yes | Static / Serverless |
| **Sleep / Cold Start** | Sleeps after **48h** idle (~30–60s wake) | Sleeps after **15m** idle (~30–60s wake) | Sleeps after **5–10m** idle | **Always-on (0ms)** |
| **Suitability** | **Recommended** (Fits ~640 MB RSS easily) | **Unsuitable** on Free/Starter (512 MB < 639.5 MB RSS) | **Unsuitable** on Free (512 MB & $1/mo cap) | **Recommended** |

---

## 2. Linux Container & GitHub Actions Verification

Because Docker is unavailable on the local macOS machine (`docker not found`), the production `Dockerfile` was validated on Linux (`ubuntu-latest`) via GitHub Actions workflow [`.github/workflows/ci.yml`](./.github/workflows/ci.yml):

- **Latest Verified CI Run:** [Run #46588268777](https://github.com/Srinith074/autovision-ai/actions/runs/46588268777) (commit `c60f107`) — **ALL 3 JOBS PASSED (`success`)**:
  1. **`Backend Unit, Security, ML & Integration Tests`:** `success` (pytest + `pytest-cov` on Python 3.11 + FFmpeg, 68.0s).
  2. **`Frontend Lint, Typecheck & Production Build`:** `success` (`oxlint`, `tsc -b && vite build`, `npm audit --audit-level=high`).
  3. **`Linux Production Container Validation`:** `success`:
     - `Build production Docker image`: **129.0s** (pre-caches `yolov8n.pt` into `/app/models/yolov8n.pt`, installs CPU-only PyTorch wheels, FFmpeg, and `backend/requirements.txt`).
     - `Verify non-root user, CPU-only PyTorch, and FFmpeg`: **13.0s** (confirmed `whoami == appuser`, `torch.cuda.is_available() == False`, `ffmpeg` & `imageio_ffmpeg` operational).
     - `Start container and run smoke tests + memory measurement`: **57.0s** (verified startup healthcheck, strict CORS allow/deny, `401` unauthenticated rejection, full 905-frame `input_video.mp4` detection, H.264 HTTP Range `206` streaming, CSV download, and graceful `docker stop`/`rm`).

*(Note: Unauthenticated GitHub API requests return `403` for raw log archives, so exact container image size and `docker stats` MB output from the Linux runner can be inspected directly in the GitHub Actions UI link above. Local macOS controlled CPU benchmark measured **639.50 MB** peak RSS.)*

---

## 3. Actual Memory & Processing Expectations

- **CPU Peak RSS (macOS ARM64, 300 frames):** **639.50 MB**
- **MPS Peak RSS (macOS ARM64, 300 frames):** **816.44 MB**
- **Expected 905-Frame Benchmark Processing Time on 2 vCPU Linux:** ~15–60 seconds depending on CPU contention (observed <57s total in GitHub Actions container smoke test including startup + download checks).

---

## 4. Production Environment Variables

Documented in [`backend/.env.example`](./backend/.env.example) and [`frontend/.env.example`](./frontend/.env.example):
- **Backend:** `AUTOVISION_ENV=production`, `COMPUTE_DEVICE=cpu`, `TRUST_PROXY_HEADERS=true`, `ALLOWED_ORIGINS=https://<frontend-domain>`, `MODEL_PATH=/app/models/yolov8n.pt`, `MAX_CONCURRENT_JOBS=1`, `MAX_QUEUED_JOBS=3`, `FILE_TTL_SECONDS=1800`.
- **Frontend:** `VITE_API_URL=https://<backend-domain>`.

---

## 5. Security Verification

- `AUTOVISION_ENV=production` disables localhost development CORS origins.
- `ALLOWED_ORIGINS` strictly whitelists the production Vercel origin.
- `TRUST_PROXY_HEADERS=true` enables accurate per-client IP rate limiting behind Hugging Face / Render reverse proxies.
- `UvicornAccessSanitizer` redacts `?token=` query strings from Uvicorn access logs.
- `frontend/vercel.json` enforces `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `X-XSS-Protection: 1; mode=block`, and `Referrer-Policy: no-referrer`.
- All uploaded videos, annotated MP4s, and CSVs require valid UUIDs and capability tokens (`X-Session-Token` or `?token=`).

---

## 6. Licensing & Asset Permissions Status

| Asset / Dependency | License | Compliance Status for Public Portfolio Demo |
| :--- | :--- | :--- |
| **Original Foundation** | MIT License ([`LICENSE`](./LICENSE), &copy; 2018 Ahmet Özlü) | **Compliant** — Original `LICENSE` and attribution retained in `README.md` and `AboutPage.tsx`. |
| **Ultralytics YOLOv8 (`ultralytics` + `yolov8n.pt`)** | **AGPL-3.0** (default) | **Compliant for open-source public portfolio** — Entire project source code is publicly disclosed on GitHub (`Srinith074/autovision-ai`). Commercial closed-source use would require an Ultralytics Enterprise License. |
| **PyTorch / OpenCV / FastAPI / React** | BSD / Apache-2.0 / MIT | **Compliant** — Permissive open-source licenses. |
| **Benchmark Video (`input_video.mp4`)** | Sourced from Ahmet Özlü's MIT repo (2018) | **Acceptable for academic/portfolio demo** with attribution. Note: upstream repo did not include a separate media-specific license file beyond MIT `LICENSE`; if commercial redistribution is ever needed, replace with an explicitly documented CC0 traffic clip. |

---

## 7. Known Limitations & Remaining Blockers

1. **Public Deployment Not Yet Created:** Per instructions, no Hugging Face Space or Vercel production deployment has been created yet; `main` branch has not been merged or pushed.
2. **Ephemeral Storage & Single Worker:** Container restarts/sleep wipe `uploads/`, `outputs/videos/`, and `reports/`, and in-memory session state is bounded to `--workers 1`.
3. **Preliminary Ground-Truth Scope:** Manual 120-frame ground-truth evaluation covers 10 physical `Car` instances (14 predicted tracks, 40% horizon fragmentation); multi-class accuracy across `Truck`, `Bus`, `Motorcycle`, and `Bicycle` remains preliminary.

---

## 8. Rollback Instructions

- **Pre-Cleanup Checkpoint:** `git checkout backup/pre-phase5` (commit `b74b012`).
- **Branch Isolation:** All Phase 1–7 work is isolated on `improvement/v2`; `main` remains untouched at `01e1252`.
