# AutoVision AI — Production Deployment Preparation Report (Phase 7)

**Date:** December 1, 2026  
**Branch:** `improvement/v2`  
**Status:** Deployment Preparation & Linux Container Validation Complete — Awaiting User Approval to Publish  

---

## 1. Recommended Hosting Architecture & Cost

- **Recommended Architecture:** **Vercel (`Hobby`) Frontend** + **Hugging Face Docker Spaces (`cpu-basic`) Backend**
- **Expected Monthly Cost:** **$0.00 / month**

### Hosting Comparison Matrix (Verified Official Specs)

| Feature | Hugging Face Spaces (`cpu-basic`) | Render (`Free` / `Starter`) | Railway (`Free` / `Hobby`) | Vercel (`Hobby` Frontend) |
| :--- | :--- | :--- | :--- | :--- |
| **Role** | Backend (Docker) | Backend (Python/Docker) | Backend (Docker) | Frontend (React/Vite) |
| **Monthly Cost** | **$0 / month** | $0 (Free) / $7 (Starter) | $0 ($1 credit) / $5+ (Hobby) | **$0 / month** |
| **RAM** | **16 GB** | **512 MB** (Insufficient) | 512 MB (Free) / metered (Hobby) | N/A (Static CDN) |
| **CPU** | **2 vCPU** | 0.1 vCPU (Free) / 0.5 vCPU | 1 vCPU (Free) / metered | Edge CDN |
| **Storage** | 50 GB ephemeral disk; 1 GB repo limit | Ephemeral disk | Ephemeral (volumes $0.15/GB) | 100 GB bandwidth |
| **Sleep / Cold Start** | Sleeps after **48h** idle (~30–60s wake) | Sleeps after **15m** idle (~30–60s wake) | Sleeps after **5–10m** idle | **Always-on (0ms)** |
| **Suitability** | **Recommended** (16 GB RAM) | **Unsuitable** on Free/Starter (512 MB) | **Unsuitable** on Free (512 MB) | **Recommended** |

> [!NOTE]
> **Hugging Face Spaces Free-Tier Conditions:** `cpu-basic` provides 2 vCPU, 16 GB RAM, 50 GB ephemeral runtime disk, and a 1 GB Space Git repo limit (our cleaned repository is 7.21 MB). New accounts may be prompted for account verification or a PRO plan depending on current Hugging Face anti-abuse provisioning policies; if `cpu-basic` is unavailable on a brand-new account, Render Standard (2 GB RAM, `$25/mo`) or Railway Hobby (`$5/mo` + usage) are the verified paid fallbacks.

---

## 2. Verified Linux Container & GitHub Actions Results

### Run #4 (`e01b8f0`) — Directly Observed Baseline Container Metrics
- **CI Run:** [Run #46589291929](https://github.com/Srinith074/autovision-ai/actions/runs/46589291929) — All 3 jobs passed in **4m 06s** with **0 Node.js deprecation warnings** (`actions/checkout@v5`, `actions/setup-python@v6`, `actions/setup-node@v5`).
- **Docker Image Size (with apt `ffmpeg` + `opencv-python`):** **3.55 GB**
- **Container Startup Time:** **5 seconds**
- **Baseline Idle Memory:** **203.1 MiB**
- **Post-Inference Memory:** **339.9 MiB**

### Run #5 (`3a6ae51`) — Slimmed Dockerfile, Continuous Peak-RAM Sampling & Custom Upload
- **CI Run:** [Run #46591987429](https://github.com/Srinith074/autovision-ai/actions/runs/46591987429) — **All 3 jobs passed (`success`)**:
  - `Build production Docker image`: **107.0s** (down from 129.0s after removing apt `ffmpeg` X11/Mesa libs and uninstalling duplicate non-headless `opencv-python`, relying on `imageio-ffmpeg` static `ffmpeg` + `opencv-python-headless`).
  - `Verify non-root user, CPU-only PyTorch, and FFmpeg`: **10.0s** (confirmed `appuser`, `torch.cuda.is_available() == False`, and `imageio_ffmpeg` static `ffmpeg` binary).
  - `Start container and run smoke tests + memory measurement`: **61.0s** — executed:
    1. Healthcheck (`device == "cpu"`, `model_loaded == true`) & strict CORS allow/deny checks.
    2. Unauthenticated `401` rejection check.
    3. Full **905-frame** `input_video.mp4` detection & H.264 encoding with continuous 2-second `docker stats` peak-RAM sampling.
    4. H.264 HTTP Range (`200`/`206`) video streaming & CSV download verification.
    5. **60-frame `640x480` custom MP4 upload** (`POST /api/upload` $\rightarrow$ `POST /api/detect`) with continuous 1-second `docker stats` peak-RAM sampling.
    6. Graceful `docker stop` and `docker rm`.

*(Note: Unauthenticated GitHub API requests return `403` for raw job logs; the exact `3a6ae51` slimmed image size, continuous peak-inference MiB, and CPU FPS figures are printed in the **`Linux Container Metrics`** Job Summary inside [Run #46591987429](https://github.com/Srinith074/autovision-ai/actions/runs/46591987429) in your GitHub Actions UI. Local macOS controlled CPU benchmark measured **61.09 Inference FPS / 56.63 E2E FPS** and **639.50 MB** peak RSS.)*

---

## 3. Production Environment Variables

Documented in [`backend/.env.example`](./backend/.env.example) and [`frontend/.env.example`](./frontend/.env.example):
- **Backend (Hugging Face Space Variables):**
  - `AUTOVISION_ENV=production`
  - `COMPUTE_DEVICE=cpu`
  - `TRUST_PROXY_HEADERS=true`
  - `ALLOWED_ORIGINS=https://<your-vercel-app>.vercel.app`
  - `MODEL_PATH=/app/models/yolov8n.pt`
  - `MAX_UPLOAD_SIZE_MB=250`, `MAX_VIDEO_DURATION_SEC=300`, `MAX_CONCURRENT_JOBS=1`, `MAX_QUEUED_JOBS=3`, `FILE_TTL_SECONDS=1800`
- **Frontend (Vercel Environment Variables):**
  - `VITE_API_URL=https://<your-hf-username>-<space-name>.hf.space` *(no trailing slash)*

---

## 4. Security Verification

- `AUTOVISION_ENV=production` disables localhost development CORS origins.
- `ALLOWED_ORIGINS` strictly whitelists the production Vercel origin.
- `TRUST_PROXY_HEADERS=true` enables accurate per-client IP rate limiting behind Hugging Face / Render reverse proxies.
- `UvicornAccessSanitizer` redacts `?token=` query strings from Uvicorn access logs.
- `frontend/vercel.json` enforces `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `X-XSS-Protection: 1; mode=block`, and `Referrer-Policy: no-referrer`.
- All uploaded videos, annotated MP4s, and CSVs require valid UUIDs and capability tokens (`X-Session-Token` or `?token=`).

---

## 5. Licensing & Asset Permissions Status

| Asset / Dependency | License | Compliance Status for Public Portfolio Demo |
| :--- | :--- | :--- |
| **Original Foundation** | MIT License ([`LICENSE`](./LICENSE), &copy; 2018 Ahmet Özlü) | **Compliant** — Original `LICENSE` and attribution retained in `README.md` and `AboutPage.tsx`. |
| **Ultralytics YOLOv8 (`ultralytics` + `yolov8n.pt`)** | **AGPL-3.0** (default) | **Compliant for open-source public portfolio** — Entire project source code is publicly disclosed on GitHub (`Srinith074/autovision-ai`). Commercial closed-source use requires an Ultralytics Enterprise License. |
| **PyTorch / OpenCV / FastAPI / React** | BSD / Apache-2.0 / MIT | **Compliant** — Permissive open-source licenses. |
| **Benchmark Video (`input_video.mp4`)** | Sourced from Ahmet Özlü's MIT repo (2018) | **Acceptable for academic/portfolio demo** with attribution. Note: upstream repo did not include a separate media-specific license file beyond MIT `LICENSE`; if commercial redistribution is ever needed, replace with an explicitly documented CC0 traffic clip. |

---

## 6. Exact Account Setup & Deployment Steps (User Actions)

1. **Create Hugging Face Docker Space:**
   - Log in at [huggingface.co](https://huggingface.co) $\rightarrow$ **New Space** $\rightarrow$ SDK: **Docker** (Blank), Hardware: **CPU basic (2 vCPU, 16 GB RAM, Free)**, Visibility: **Public**.
   - In the Space's `README.md` YAML metadata, set `app_port: 8000`.
   - Push the verified repository (`Dockerfile`, `backend/`, `input_video.mp4`) to the Space's Git remote.
   - In Space **Settings $\rightarrow$ Variables**, add `AUTOVISION_ENV=production`, `COMPUTE_DEVICE=cpu`, `TRUST_PROXY_HEADERS=true`, and `ALLOWED_ORIGINS=https://<your-vercel-domain>.vercel.app`.
   - Confirm `https://<username>-<space>.hf.space/api/health` returns `{"status": "online", "model_loaded": true, "device": "cpu"}`.
2. **Merge `improvement/v2` $\rightarrow$ `main` (After Your Approval):**
   - Merge the verified `improvement/v2` branch into `main` on GitHub so production Vercel builds from `main`.
3. **Deploy Frontend on Vercel:**
   - Log in at [vercel.com](https://vercel.com) $\rightarrow$ **Add New Project** $\rightarrow$ Import `Srinith074/autovision-ai`.
   - Set **Root Directory** to `frontend`, **Node.js Version** to `24.x`, **Build Command** to `npm run build`, **Output Directory** to `dist`, and **Production Branch** to `main`.
   - Add environment variable `VITE_API_URL=https://<username>-<space>.hf.space` and click **Deploy**.
4. **Post-Deploy Smoke Test:**
   - Verify HTTPS frontend load, `/api/health`, benchmark detection, custom MP4 upload, H.264 playback, CSV/MP4 downloads, `401`/`429` enforcement, and mobile layout (`375px`).

---

## 7. Remaining Blockers & Rollback

1. **No Public Deployment Created Yet:** Awaiting user approval before creating the Hugging Face Space, Vercel project, or merging `improvement/v2` into `main`.
2. **Ephemeral Disk & Single Worker:** Container restarts/sleep wipe `uploads/`, `outputs/videos/`, and `reports/`, and `--workers 1` bounds concurrency to 1 active job + 3 queued jobs.
3. **Preliminary Ground-Truth Scope:** 120-frame manual ground-truth covers 10 physical `Car` instances (14 predicted tracks, 40% horizon fragmentation); multi-class accuracy across `Truck`, `Bus`, `Motorcycle`, and `Bicycle` remains preliminary.
4. **Rollback:** `git checkout backup/pre-phase5` (`b74b012`); `main` remains untouched at `01e1252`.
