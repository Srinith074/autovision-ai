# AutoVision AI — Phased Implementation Plan

This plan prioritizes fixes for every confirmed finding in [AUDIT.md](./AUDIT.md) across Phases 2–7.

> **Approval Gate:** No application source code will be modified, nor legacy files deleted, until Phase 1 is reviewed and approved.

---

## Phase 2 — Backend Security & Session Hardening (Status: COMPLETED & VERIFIED)

All Phase 2 requirements implemented and verified with `backend/tests/test_security.py` (37 assertions passing):
1. **Replace `video_path` with Validated `upload_id`:**
   - `POST /api/upload` saves files using a server-generated `upload_id` (`uuid4().hex`) under `UPLOADS_DIR`, storing sanitized `Path(file.filename).name` only as display metadata.
   - `DetectionRequest` accepts `upload_id: Optional[str]` and `use_sample: bool` (rejecting arbitrary filesystem paths).
   - Validated `session_id` format (strict hex/regex) and verified `.resolve().is_relative_to(...)` on all file operations.
2. **Private Session Isolation & Token Auth:**
   - Issued 128-bit `session_id` + `session_token` (`secrets.token_urlsafe(24)`) on `POST /api/detect`.
   - Protected `/api/status/{id}`, `/api/results/{id}`, `/api/stream/video/{id}`, `/api/download/video/{id}`, and `/api/download/csv/{id}` with `X-Session-Token` (or `?token=` for media/download links).
   - Removed public `StaticFiles` mounts (`/uploads`, `/outputs/videos`) and removed global `/api/latest-result` cross-user leakage.
3. **Upload, Media, Rate & Concurrency Controls:**
   - Validated non-empty uploads, extension + OpenCV container readability (`cv2.VideoCapture` open + >= 1 decodable frame) on upload.
   - Enforced `MAX_UPLOAD_SIZE_MB`, `MAX_VIDEO_DURATION_SEC`, `MAX_VIDEO_FRAMES`, and `MAX_VIDEO_RESOLUTION`.
   - Added per-IP sliding-window rate limiting on `/api/upload` and `/api/detect` (`429`), and bounded concurrent inference jobs via `ThreadPoolExecutor` (`MAX_CONCURRENT_JOBS=1`).
4. **TTL Cleanup, CORS & Error Sanitization:**
   - Background cleanup task deleting expired uploads, annotated videos, CSVs, and stale sessions.
   - Restricted `CORSMiddleware` to explicit `ALLOWED_ORIGINS` (dropped `*.vercel.app` wildcard regex and `allow_credentials=False`).
   - Logged tracebacks server-side; returned sanitized error messages to clients.

---

## Phase 3 — ML Pipeline & Browser-Playable Video Encoding (Status: COMPLETED & VERIFIED)

All Phase 3 requirements implemented and verified with `test_tracker_isolation.py`, `test_device_benchmark.py`, and `verify_chrome_video.mjs`:
1. **Per-Session Tracker Isolation & Explicit ByteTrack:**
   - Decoupled shared YOLO inference (`model.predict()` under thread lock) from a **per-session ByteTrack instance** (`BYTETracker(args=cfg)` from `bytetrack.yaml`). Sequential and concurrent runs consistently reset to Track ID 1 without ID accumulation.
2. **Fix Classification Consistency & Duplicate Counting:**
   - Replaced first-frame class locking with **confidence-weighted class voting** across all observations of each trajectory.
   - Enabled all 5 vehicle classes: `Car`, `Truck`, `Bus`, `Motorcycle`, `Bicycle`.
   - Enforced `min_track_frames=3` to filter single-frame false alarms.
3. **Browser-Compatible H.264 Encoding & Robust Video I/O:**
   - Implemented `H264VideoEncoder` piping raw BGR frames to FFmpeg (`libx264`, `yuv420p`, `+faststart`).
   - Verified active Chrome playback via automated CDP (`readyState: 4`, `error: null`, duration `37.69s`, active playback).
   - Handled empty/corrupt videos with immediate runtime rejection and clean resource release.
4. **Apple MPS Support & Device Benchmarks:**
   - Added device selection (`mps`, `cuda`, `cpu`) with auto CPU fallback.
   - Apple MPS benchmarked at **114.5 Inference FPS** (vs 60.1 FPS on CPU, 1.91x speedup).
   - Full evaluation report documented in [ML_EVALUATION.md](./ML_EVALUATION.md) with 10-vehicle ground-truth dataset (100% recall, 100% classification accuracy, 83.3% F1 score).

---

---

## Phase 4 — Frontend Fixes & Responsive UX (Status: COMPLETED & VERIFIED)

All Phase 4 requirements implemented and validated via `backend/tests/test_frontend_e2e.mjs` and documented in [FRONTEND_QA.md](./FRONTEND_QA.md):
1. **Fix API Routing:** Default `API_HOST_URL` in `frontend/src/services/api.ts` to `''` (relative Vite proxy) when `VITE_API_URL` is unset, and updated `frontend/.env.example`.
2. **Lift Session State & Safe Polling:** Implemented `DetectionContext` backed by `sessionStorage`. Active processing continues across page navigation; browser refresh restores session state without capability token leaks. Sequential `setTimeout` polling with `AbortController` replaced overlapping `setInterval`.
3. **Complete 5-Class UI, Video Streaming & Drag-and-Drop:** Integrated `Bicycle` across Dashboard, live Detection HUD, and Results KPI grid. Wired drag-and-drop file upload with format/size validation. Embedded `<video>` using authenticated inline stream with `referrerpolicy="no-referrer"` and error fallback.
4. **Mobile Responsiveness, Accessibility & Clean Copy:** Responsive mobile drawer in `Sidebar.tsx` (verified zero overflow on 375px, 390px, 768px, 1024px, 1440px). Updated title to `AutoVision AI`, added radar SVG favicon, enriched `AboutPage.tsx` with architecture and MIT attribution, and resolved all 14 `oxlint` warnings (0 warnings, 0 errors). Captured 9 desktop and mobile screenshots in `docs/screenshots/`.

---

## Phase 5 — Repository Cleanup (Status: COMPLETED & VERIFIED)

All Phase 5 requirements implemented and verified on the `improvement/v2` branch and documented in [REPOSITORY_CLEANUP.md](./REPOSITORY_CLEANUP.md):
1. **Safety Recovery Checkpoint:** Created Git checkpoint commit `b74b012` and local backup branch `backup/pre-phase5` before deleting any files.
2. **Remove Verified Unused Components:** Deleted 133 unused files (TF 1.4 checkpoints in `ssd_mobilenet_v1_coco_2018_01_28/`, `utils/`, `vehicle_detection_main.py`, obsolete test scripts, and dead duplicate "v2" subsystems). Reclaimed 36.78 MB (83.6% reduction in tracked size: 43.99 MB $\rightarrow$ 7.21 MB across 74 files).
3. **Preserve Lineage & Licensing:** Retained `LICENSE` (MIT Copyright (c) 2018 Ahmet Özlü), `input_video.mp4` benchmark sample, and updated full attribution in `README.md` and `AboutPage.tsx`.
4. **Modernize Test Suites:** Replaced hardcoded remote URLs with configurable `AUTOVISION_TEST_URL` defaulting to localhost; added `test_integration_flow.py` with capability token testing; removed obsolete unauthenticated `test_remote_upload.py`.
5. **Consolidate Dependencies & Docker:** Pinned `backend/requirements.txt` and root `requirements.txt` (`opencv-python-headless`, `httpx`); verified clean install in isolated Python 3.11 virtual environment; updated `Dockerfile` to `python:3.11-slim` with non-root user `appuser` and healthchecks; modernized `docker-compose.yml`; created `.dockerignore`; updated `.gitignore`.

---

## Phase 6 — Automated Testing Suite & Verification (Status: COMPLETED & VERIFIED)

All Phase 6 requirements implemented and verified on the `improvement/v2` branch and documented in [TESTING.md](./TESTING.md):
1. **Unified Test Framework:** Created `pytest.ini` and `backend/tests/conftest.py` with isolated fixtures and marker separation (`unit`, `security`, `ml`, `integration`, `live_server`, `benchmark`).
2. **Backend Unit, Security, ML & Integration Suites:** Implemented `test_unit_security_and_storage.py`, `test_security_regressions.py`, `test_ml_pipeline.py`, and `test_integration_workflow.py`. Added `UvicornAccessSanitizer` in `backend/app/main.py` to redact `?token=` query parameters from Uvicorn access logs.
3. **Coverage & Results:** Default CI suite passed **37/37** (7 `live_server` deselected) in 4.59s with **70% total branch+line coverage** (`security.py` 77%, `pipeline.py` 71%, `main.py` 67%). Full suite with live server passed **44/44** in 43.21s.
4. **Controlled Hardware Benchmarks:** Executed 3-run controlled benchmark (`run_controlled_benchmark.py`), resolving earlier single-run variances and updating `ML_EVALUATION.md` and `README.md` with median/min/max figures and preliminary ground-truth caveats.
5. **Frontend & Dependency Audits:** `oxlint` (0 warnings/errors), `vite build` (179ms), `test_frontend_e2e.mjs` (all 7 Chrome CDP stages), `pip check` (0 broken requirements), and `npm audit` (0 vulnerabilities) all passed.
6. **CI Workflow:** Created `.github/workflows/ci.yml` for automated Python 3.11 + Node 24 checks on pushes and PRs.

---

## Phase 7 — Production Deployment Preparation (Status: COMPLETED & VERIFIED — Awaiting Publish Approval)

All Phase 7 preparation requirements implemented and documented in [DEPLOYMENT_REPORT.md](./DEPLOYMENT_REPORT.md) and [DEPLOYMENT.md](./DEPLOYMENT.md):
1. **GitHub Actions & Linux Container Validation:** Added `docker-validation` job to `.github/workflows/ci.yml` and verified [Run #46588268777](https://github.com/Srinith074/autovision-ai/actions/runs/46588268777) (`success` across all 3 jobs on `ubuntu-latest`).
2. **Hosting Comparison & Recommendation:** Verified Hugging Face Docker Spaces `cpu-basic` (16 GB RAM, 2 vCPU, `$0/mo`) + Vercel Hobby (`$0/mo`) as the optimal free architecture, ruling out 512 MB free tiers due to 639.50 MB CPU peak RSS.
3. **Container & Security Hardening:** Pre-cached `yolov8n.pt` in `Dockerfile`, defaulted `TRUST_PROXY_HEADERS=true`, added `Referrer-Policy: no-referrer` to `frontend/vercel.json`, created `backend/.env.example`, and updated `render.yaml`.
4. **Licensing & Asset Audit:** Documented MIT (`LICENSE`), Ultralytics AGPL-3.0 open-source compliance, and `input_video.mp4` provenance in `README.md` and `DEPLOYMENT_REPORT.md`.
5. **Ready for Deployment:** Smoke test checklist and exact deployment steps documented; no public deployments or `main` merges performed.
