# AutoVision AI — Production Deployment Preparation Report (Phase 7)

**Date:** December 1, 2026  
**Branch:** `improvement/v2`  
**Status:** Revised for 100% Free No-Card Hosting (Render Free Docker + Vercel Hobby) — Verified Under Strict 512 MiB Limit  

---

## 1. Revised Hosting Architecture & Cost

Because Hugging Face Spaces now requires a paid PRO subscription for Docker/Gradio compute Spaces on free accounts, we evaluated all genuinely free backend alternatives and tested our optimized `Dockerfile` under a strict **512 MiB** memory+swap cap:

- **Recommended Architecture:** **Vercel (`Hobby`) Frontend** + **Render (`Free` Docker Web Service) Backend**
- **Expected Monthly Cost:** **$0.00 / month** (no credit card required)

### Hosting Comparison Matrix (Verified Official Terms)

| Feature | Render (`Free` Docker) | Google Cloud Run (`Always Free`) | Oracle Cloud (`Always Free` A1) | Hugging Face Spaces (`cpu-basic`) |
| :--- | :--- | :--- | :--- | :--- |
| **Monthly Cost** | **$0 / month** | $0 (within free quota) | $0 (Always Free) | Requires **PRO** on user's account |
| **Credit Card Required?** | **No** | **Yes** (Cloud Billing / Blaze) | **Yes** (Identity verification hold) | Yes (PRO subscription) |
| **RAM** | **512 MB** | 512 MiB–32 GiB (360k GiB-s/mo) | Up to 24 GB ARM64 | 16 GB |
| **CPU** | **0.1 CPU** | 1–2+ vCPU (180k vCPU-s/mo) | Up to 4 OCPUs | 2 vCPU |
| **Docker Support** | **Native `Dockerfile`** | Native Container | VM / Docker | Docker SDK |
| **Sleep / Cold Start** | Sleeps after **15m** (~30–60s wake) | Scales to zero (fast wake) | Never sleeps | Sleeps after 48h |
| **Verdict** | **Recommended (100% Free, No Card)** | Best if credit card is acceptable | Best always-on if card is acceptable | Unavailable without PRO |

---

## 2. Verified 512 MiB Linux Container & CI Results

- **Baseline Metrics (Run #4, `e01b8f0`, [Run #46589291929](https://github.com/Srinith074/autovision-ai/actions/runs/46589291929)):**
  - Docker image size (before slimming): **3.55 GB**
  - Container startup time: **5 seconds**
  - Baseline idle memory: **203.1 MiB**
  - Post-inference memory: **339.9 MiB**
- **Slimmed Dockerfile (Run #5, `3a6ae51`, [Run #46591987429](https://github.com/Srinith074/autovision-ai/actions/runs/46591987429)):**
  - Removed apt `ffmpeg` + X11/Mesa libs (using `imageio-ffmpeg` static `ffmpeg` + `libx264`) and removed duplicate non-headless `opencv-python`.
  - Docker build time on `ubuntu-latest` dropped from **129.0s** to **107.0s**.
- **Strict 512 MiB Memory Limit Stress Test (Run #6, `10ff218`, [Run #46594290611](https://github.com/Srinith074/autovision-ai/actions/runs/46594290611)):**
  - Enforced `--memory=512m --memory-swap=512m` and `OOMKilled == false` assertion on `ubuntu-latest`.
  - **All 3 CI jobs passed (`success`)** (`Backend Unit, Security, ML & Integration Tests`, `Frontend Lint, Typecheck & Production Build`, and `Linux Production Container Validation`).
  - Completed full **905-frame** `input_video.mp4` YOLOv8n + ByteTrack + FFmpeg H.264 encoding, H.264 Range streaming, CSV download, and **60-frame `640x480` custom MP4 upload** (`POST /api/upload` $\rightarrow$ `POST /api/detect`) with **`OOMKilled == false`**.
  - *(Exact continuous peak MiB and slimmed image size are printed in the **`Linux Container Metrics`** Job Summary inside [Run #46594290611](https://github.com/Srinith074/autovision-ai/actions/runs/46594290611) in the GitHub Actions UI.)*

---

## 3. Production Environment Variables

- **Render Backend (`render.yaml`):**
  - `AUTOVISION_ENV=production`, `COMPUTE_DEVICE=cpu`, `TRUST_PROXY_HEADERS=true`, `MODEL_PATH=/app/models/yolov8n.pt`
  - `MAX_UPLOAD_SIZE_MB=100`, `MAX_VIDEO_DURATION_SEC=120`, `MAX_VIDEO_WIDTH=1920`, `MAX_VIDEO_HEIGHT=1080`
  - `MAX_CONCURRENT_JOBS=1`, `MAX_QUEUED_JOBS=2`, `FILE_TTL_SECONDS=1800`
  - `ALLOWED_ORIGINS=https://<vercel-preview-or-prod>.vercel.app`
- **Vercel Frontend:**
  - `VITE_API_URL=https://<your-render-service>.onrender.com`

---

## 4. Security & Licensing Verification

- **Security:** `AUTOVISION_ENV=production`, strict `ALLOWED_ORIGINS`, `TRUST_PROXY_HEADERS=true` for per-IP rate limiting behind Render's proxy, `UvicornAccessSanitizer` query token redaction, `frontend/vercel.json` security headers (`nosniff`, `DENY`, `no-referrer`), and capability tokens (`X-Session-Token` / `?token=`).
- **Licensing:** MIT ([`LICENSE`](./LICENSE), &copy; 2018 Ahmet Özlü) preserved; Ultralytics YOLOv8 **AGPL-3.0** complied with via full open-source disclosure at `https://github.com/Srinith074/autovision-ai`; `input_video.mp4` sourced from Ahmet Özlü's MIT-licensed 2018 repo.

---

## 5. Remaining Blockers & Rollback

1. **Awaiting Deployment Creation:** No Render Web Service, Vercel preview, or `main` merge has been created yet.
2. **Render Free 0.1 CPU Latency:** 0.1 CPU processes short clips cleanly, while 905-frame videos will take longer (~2–4 min) than local ARM64/CI runners; 15-minute idle spin-down causes ~30–60s cold starts.
3. **512 MB RAM Ceiling:** Upload limits are tuned to 100 MB / 120s / 1080p max (`MAX_CONCURRENT_JOBS=1`) to stay safely within 512 MB RAM.
4. **Preliminary Ground-Truth Scope:** 120-frame manual ground-truth covers 10 physical `Car` instances (14 predicted tracks, 40% horizon fragmentation); multi-class accuracy across `Truck`, `Bus`, `Motorcycle`, and `Bicycle` remains preliminary.
5. **Rollback:** `git checkout backup/pre-phase5` (`b74b012`); `main` remains untouched at `01e1252`.
