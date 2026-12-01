# AutoVision AI — Production Deployment Guide

This guide documents the verified production deployment architecture for **AutoVision AI**:
- **Frontend:** **Vercel** (React 19 + Vite SPA, `$0/month` Hobby Tier)
- **Backend:** **Hugging Face Docker Spaces** (`cpu-basic`, 2 vCPU, **16 GB RAM**, `$0/month`)

> [!IMPORTANT]
> **Why Hugging Face Docker Spaces instead of Render Free Tier?**
> Controlled benchmarking (`backend/tests/run_controlled_benchmark.py`) measured **639.50 MB** peak RSS memory on CPU for PyTorch + YOLOv8n + OpenCV. Render's Free Tier (and Starter Tier) provides only **512 MB RAM**, which causes Out-Of-Memory (OOM) failures. Hugging Face Docker Spaces (`cpu-basic`) provides **16 GB RAM** and **2 vCPU** for **$0/month**.

---

## Architecture Overview

```
 [ Client Browser ]
        │
        ├─────────────────────────────────────────────────┐
        ▼ (HTTPS)                                         ▼ (HTTPS)
┌──────────────────────────┐                    ┌──────────────────────────┐
│     Vercel Frontend      │                    │  HF Docker Space Backend │
│     (React 19 + Vite)    │ ──── API Calls ──> │ (FastAPI + YOLOv8 + FFmpeg)
│  autovision.vercel.app   │                    │  <user>-autovision.hf.space
└──────────────────────────┘                    └──────────────────────────┘
                                                              │
                                                ┌─────────────┴─────────────┐
                                                ▼                           ▼
                                      [ Pre-cached Weights ]      [ Ephemeral Storage ]
                                       (/app/models/yolov8n.pt)   (uploads/ & outputs/, 30m TTL)
```

---

## 1. Backend Deployment: Hugging Face Docker Spaces (`cpu-basic`)

1. Create a new Space on [Hugging Face Spaces](https://huggingface.co/spaces):
   - **SDK:** `Docker` (Blank template)
   - **Hardware:** `CPU basic (2 vCPU, 16 GB RAM)` — **$0/month**
   - **Visibility:** Public (required for free public portfolio API access and AGPL-3.0 open-source compliance)
2. Ensure the Space's `README.md` YAML metadata header specifies port `8000` (matching the `Dockerfile`):
   ```yaml
   ---
   title: AutoVision AI Backend
   emoji: 🚗
   colorFrom: blue
   colorTo: indigo
   sdk: docker
   app_port: 8000
   ---
   ```
3. Push the verified repository (`Dockerfile`, `backend/`, `input_video.mp4`) to the Space repository (or sync from GitHub).
4. Configure **Variables & Secrets** in Space Settings:
   | Variable | Value | Purpose |
   | :--- | :--- | :--- |
   | `AUTOVISION_ENV` | `production` | Disables localhost dev CORS origins |
   | `COMPUTE_DEVICE` | `cpu` | Forces CPU PyTorch inference |
   | `TRUST_PROXY_HEADERS` | `true` | Extracts real client IP from `X-Forwarded-For` for rate limiting |
   | `ALLOWED_ORIGINS` | `https://your-app.vercel.app` | Exact production frontend origin (no `*`) |
   | `MAX_UPLOAD_SIZE_MB` | `250` | Maximum video upload size |
   | `MAX_VIDEO_DURATION_SEC` | `300` | Maximum video duration (5 minutes) |
   | `MAX_CONCURRENT_JOBS` | `1` | Single-worker inference to bound RAM & CPU |
   | `MAX_QUEUED_JOBS` | `3` | Rejects burst traffic cleanly with HTTP 429 |
   | `FILE_TTL_SECONDS` | `1800` | Automatic 30-minute cleanup of uploads/outputs |
5. Verify the Space reaches `Running` and `https://<your-space>.hf.space/api/health` returns `{"status": "online", "model_loaded": true, "device": "cpu"}`.

> [!NOTE]
> **Cold Starts & Sleeping:** Free `cpu-basic` Spaces sleep after **48 hours** of no incoming traffic and wake in ~30–60 seconds on the next request. `yolov8n.pt` is pre-cached inside the Docker image (`/app/models/yolov8n.pt`) to minimize wake-up latency.

---

## 2. Frontend Deployment: Vercel (React 19 + Vite)

1. Log in to [Vercel](https://vercel.com) and import `Srinith074/autovision-ai`.
2. Configure **Project Settings**:
   - **Framework Preset:** `Vite`
   - **Root Directory:** `frontend`
   - **Node.js Version:** `24.x` (LTS)
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
   - **Production Branch:** Set to `main` (do not auto-deploy unverified feature branches until merged).
3. Under **Environment Variables**, set:
   - `VITE_API_URL`: `https://<your-space>.hf.space` *(no trailing slash)*
4. `frontend/vercel.json` automatically configures SPA rewrites (`/(.*) -> /index.html`) and security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `X-XSS-Protection: 1; mode=block`, `Referrer-Policy: no-referrer`).

---

## 3. Production Smoke Test Checklist

After deploying to Vercel + Hugging Face Spaces, verify:
- [ ] Public frontend loads over HTTPS with 0 console errors.
- [ ] `GET /api/health` returns `200 OK`, `model_loaded: true`, `device: "cpu"`.
- [ ] Benchmark detection (`input_video.mp4`) completes and shows progress updates.
- [ ] Custom MP4 upload succeeds; corrupt/oversized/invalid-extension uploads are rejected (`400`/`413`).
- [ ] All 5 vehicle class cards (`Car`, `Truck`, `Bus`, `Motorcycle`, `Bicycle`) render correctly.
- [ ] Annotated H.264 video plays inline in Chrome (and Safari if available) and supports HTTP Range seeking.
- [ ] Video download (`.mp4`) and CSV report download (`.csv`) succeed.
- [ ] Responsive mobile layout (`375px` / `390px`) has 0 horizontal overflow.
- [ ] Refreshing browser restores active/completed session from `sessionStorage`.
- [ ] Unauthenticated requests to `/api/status/{id}`, `/api/results/{id}`, `/api/stream/video/{id}`, and `/api/download/csv/{id}` return `401`/`403`.
- [ ] Rapid repeated `/api/detect` or `/api/upload` requests trigger `429 Too Many Requests`.
- [ ] Cold start wake-up after sleep recovers cleanly in the UI.
