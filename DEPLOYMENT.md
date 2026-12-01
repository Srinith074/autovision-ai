# AutoVision AI — Production Deployment Guide

This guide documents the **100% free, no-credit-card-required** production deployment architecture for **AutoVision AI**:
- **Frontend:** **Vercel (`Hobby`)** — React 19 + Vite SPA (`$0/month`, global CDN, automatic HTTPS)
- **Backend:** **Render (`Free` Docker Web Service)** — FastAPI + YOLOv8n + ByteTrack + FFmpeg (`$0/month`, 512 MB RAM, 0.1 CPU, no credit card required)

> [!NOTE]
> **Why Render Free (Docker)?**
> Hugging Face Docker Spaces now requires a paid PRO subscription on new/free accounts, while Google Cloud Run and Oracle Cloud Always Free require a credit/debit card on file. We tested the optimized `Dockerfile` in GitHub Actions under a strict `--memory=512m --memory-swap=512m` limit ([Run #46594290611](https://github.com/Srinith074/autovision-ai/actions/runs/46594290611)), and it completed full 905-frame benchmark inference, H.264 encoding, and a 60-frame custom MP4 upload with `OOMKilled == false`.

---

## Architecture Overview

```
 [ Client Browser ]
        │
        ├─────────────────────────────────────────────────┐
        ▼ (HTTPS)                                         ▼ (HTTPS)
┌──────────────────────────┐                    ┌──────────────────────────┐
│     Vercel Frontend      │                    │   Render Free Backend    │
│     (React 19 + Vite)    │ ──── API Calls ──> │ (Docker: FastAPI + YOLO) │
│  autovision.vercel.app   │                    │ autovision.onrender.com  │
└──────────────────────────┘                    └──────────────────────────┘
                                                              │
                                                ┌─────────────┴─────────────┐
                                                ▼                           ▼
                                      [ Pre-cached Weights ]      [ Ephemeral Storage ]
                                       (/app/models/yolov8n.pt)   (uploads/ & outputs/, 30m TTL)
```

---

## 1. Backend Deployment: Render Free (Docker Web Service)

1. Sign in to [dashboard.render.com](https://dashboard.render.com) (no credit card required for Free tier).
2. Click **New +** $\rightarrow$ **Web Service** $\rightarrow$ connect `Srinith074/autovision-ai`.
3. Configure settings:
   - **Name:** `autovision-ai-backend`
   - **Branch:** `improvement/v2` (for preview) or `main` (after release merge)
   - **Language / Runtime:** `Docker`
   - **Root Directory:** `.` (repository root)
   - **Dockerfile Path:** `./Dockerfile`
   - **Instance Type:** `Free ($0/month)` — 512 MB RAM, 0.1 CPU
   - **Health Check Path:** `/api/health`
4. Add **Environment Variables**:
   | Key | Value | Purpose |
   | :--- | :--- | :--- |
   | `AUTOVISION_ENV` | `production` | Disables localhost dev CORS origins |
   | `COMPUTE_DEVICE` | `cpu` | Forces CPU PyTorch inference |
   | `TRUST_PROXY_HEADERS` | `true` | Extracts real client IP from `X-Forwarded-For` |
   | `MODEL_PATH` | `/app/models/yolov8n.pt` | Uses pre-cached weights inside image |
   | `ALLOWED_ORIGINS` | `https://your-app.vercel.app` | Exact Vercel preview/production URLs (comma-separated, no `*`) |
   | `MAX_UPLOAD_SIZE_MB` | `100` | Safe upload cap for 512 MB container |
   | `MAX_VIDEO_DURATION_SEC` | `120` | Safe duration cap for 0.1 CPU demo |
   | `MAX_VIDEO_WIDTH` | `1920` | Max 1080p width to stay within 512 MB RAM |
   | `MAX_VIDEO_HEIGHT` | `1080` | Max 1080p height to stay within 512 MB RAM |
   | `MAX_CONCURRENT_JOBS` | `1` | Single-worker inference |
   | `MAX_QUEUED_JOBS` | `2` | Rejects burst traffic cleanly with HTTP 429 |
   | `FILE_TTL_SECONDS` | `1800` | Automatic 30-minute cleanup |

5. Click **Create Web Service**. Wait for the Docker build and confirm `https://<your-service>.onrender.com/api/health` returns `{"status": "online", "model_loaded": true, "device": "cpu"}`.

> [!NOTE]
> **Cold Starts & CPU Speed:** Render Free spins down after **15 minutes** of inactivity (~30–60s wake-up) and allocates **0.1 CPU**. Short 5–15s traffic clips process quickly, while the full 905-frame benchmark video may take ~2–4 minutes on 0.1 CPU.

---

## 2. Frontend Deployment: Vercel (`Hobby`)

1. Sign in to [vercel.com](https://vercel.com) and open your existing AutoVision AI project (or import `Srinith074/autovision-ai`).
2. Configure **Project Settings**:
   - **Framework Preset:** `Vite`
   - **Root Directory:** `frontend`
   - **Node.js Version:** `24.x` (LTS)
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
3. Under **Environment Variables**, set:
   - `VITE_API_URL`: `https://<your-service>.onrender.com` *(no trailing slash)*
4. Deploy a **Preview** from `improvement/v2` first, add the exact preview URL to `ALLOWED_ORIGINS` on Render, and run the hosted smoke tests before merging into `main`.

---

## 3. Production Smoke Test Checklist

- [ ] Public frontend loads over HTTPS with 0 console errors.
- [ ] `GET /api/health` returns `200 OK`, `model_loaded: true`, `device: "cpu"`.
- [ ] Benchmark detection (`input_video.mp4`) completes and shows progress updates.
- [ ] Custom MP4 upload succeeds; corrupt/oversized/invalid-extension uploads are rejected (`400`/`413`).
- [ ] All 5 vehicle class cards (`Car`, `Truck`, `Bus`, `Motorcycle`, `Bicycle`) render correctly.
- [ ] Annotated H.264 video plays inline and supports HTTP Range seeking.
- [ ] Video download (`.mp4`) and CSV download (`.csv`) succeed.
- [ ] Responsive mobile layout (`375px` / `390px`) has 0 horizontal overflow.
- [ ] Browser refresh restores active/completed session from `sessionStorage`.
- [ ] Unauthenticated requests return `401`/`403`; burst requests trigger `429`.
