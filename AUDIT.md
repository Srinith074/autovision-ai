# AutoVision AI — Phase 1 Technical & Security Audit

**Branch audited:** `improvement/v2` (at commit `01e1252`)  
**Audit environment:** macOS (Apple Silicon), Python 3.11.15 (`.venv`), PyTorch 2.15.0 (MPS available), Ultralytics 8.4.222, OpenCV 5.1.0, Node.js v24.22.3, Google Chrome (headless CDP)  
**Testing target:** Localhost only (`http://127.0.0.1:8000` backend, `http://127.0.0.1:5174` frontend dev server proxying to `8000`). Remote production scripts (`test_remote_flow.py`, `test_remote_upload.py`) were **not** executed.

---

## 1. Executive Summary

AutoVision AI has a working core prototype (`backend/app/main.py` + `backend/app/detection/pipeline.py` + `frontend/`), and the localhost API + sample video workflow passes functionally. However, deep Phase 1 testing uncovered the exact root causes of the **embedded Chrome video playback failure (`mp4v` / `FMP4` codec)**, **critical backend path traversal & session-isolation vulnerabilities**, **cross-session and cross-thread YOLO/ByteTrack state corruption**, **first-frame vehicle class locking (`Car: 11, Truck: 0`)**, **hardcoded production Render fallback URLs**, **unused duplicate backend/legacy TensorFlow code**, and **Render Free Tier 512 MB RAM OOM risk**.

### Priority Summary

| Severity | Count | Key Areas |
| :--- | :---: | :--- |
| **Critical** | 4 | Arbitrary filesystem path read (`video_path`), shared YOLO/tracker state corruption across sessions/threads, hardcoded production Render fallback in frontend `api.ts`, Render Free Tier 512 MB RAM OOM risk |
| **High** | 9 | Upload filename path traversal & 500 error path leak, public static exposure + global `latest-result` leak, missing upload/video/concurrency/rate limits, `mp4v` (`FMP4`) Chrome playback failure (`DEMUXER_ERROR_NO_SUPPORTED_STREAMS`), first-frame vehicle class locking (`Car: 11, Truck: 0`), unvalidated `VideoWriter`/empty videos, lost session state on navigation, overlapping polling requests, missing `Bicycle` UI metrics |
| **Medium** | 8 | Overly permissive `*.vercel.app` CORS with `allow_credentials=True`, implicit `tracktrack.yaml` instead of configured ByteTrack, Apple MPS ignored, missing video HUD `Bicycle` count, broken drag-and-drop claim & mobile `375px` overflow (`scrollWidth: 648`), misleading README/UI claims, unpinned duplicate `requirements.txt`, outdated TF 1.4 Dockerfiles |
| **Low** | 3 | 14 `oxlint` warnings, unused `current_frame_dets` / dead imports, hardcoded `autovision-ai-0xcx.onrender.com` in `backend/tests/test_remote_*.py` |

---

## 2. Git History, Secret Scan & Dependency Vulnerability Audit

### 2.1 Complete Git History Secret Scan
- **Scope:** All 5 commits (`cabdcd4`, `ef87d81`, `66c68f2`, `b3b19ba`, `01e1252`), 192 unique non-binary blobs across all reachable trees.
- **Checks:** AWS keys (`AKIA...`), generic `sk-` keys, GitHub tokens (`gh[pousr]_`), Google API keys (`AIza...`), PEM private keys, Bearer tokens, database credential URIs, hardcoded secret/password assignments, and `.env*` files.
- **Result:** **0 secrets found.** Only `.env.example` and `frontend/.env.example` are committed. Legacy `utils/` / `vehicle_detection_main.py` files retain original public author metadata (`Ahmet Ozlu`, `ahmetozlu93@gmail.com`, 2018) and MIT `LICENSE`.

### 2.2 Dependency & Environment Vulnerability Audit
- **Frontend (`npm audit --json` under Node v24.22.3):** **0 vulnerabilities** across 168 dependencies (45 prod, 123 dev, 89 optional).
- **Backend (`.venv/bin/pip check`):** **No broken requirements.**
- **Backend OSV.dev CVE Batch Query (`api.osv.dev/v1/querybatch`):** Queried all 61 installed Python packages in `.venv` against PyPI advisories — **0 known vulnerabilities found** in currently installed versions.
- **Dependency Hygiene Issues:**
  - `requirements.txt` and `backend/requirements.txt` are duplicates with unpinned `>=` ranges (risk of future breaking upgrades).
  - `.venv` has both `opencv-python` and `opencv-python-headless` (`5.1.0.95`) installed simultaneously.
  - System PATH note: `/opt/homebrew/bin/node` (Node 26) fails with missing `libsimdjson.33.dylib`; Node 24 (`/opt/homebrew/opt/node@24/bin`) works cleanly.

---

## 3. Root Cause Investigation: Chrome Embedded Video Playback Failure

The user verified that downloaded `.mp4` videos play locally on macOS (QuickTime), while embedded `<video>` playback in Chrome fails. We investigated via **Chrome headless CDP** (console, network, DOM `<video>` state), **HTTP response headers**, and **MP4 atom parsing**:

1. **HTTP Response Headers (`127.0.0.1:8000`):**
   - `GET /api/download/video/session_a03a067a` (with `Range: bytes=0-1023`) returned `HTTP 206 Partial Content`, `content-type: video/mp4`, `accept-ranges: bytes`, `content-range: bytes 0-1023/11443202`, and `content-disposition: attachment; filename="AutoVision_session_a03a067a_annotated.mp4"`.
   - `GET /outputs/videos/session_a03a067a_annotated.mp4` returned `HTTP 206`, `content-type: video/mp4`, `accept-ranges: bytes`, with no `content-disposition`.
   - Conclusion: **HTTP status, range requests, and MIME headers are valid.**

2. **MP4 Container & Codec Atom Inspection (`stsd` box):**
   - `input_video.mp4` uses **`avc1` + `avcC` (H.264)** (`ftyp major=f4v `, `moov` at offset `2424656`).
   - Annotated output `outputs/videos/session_a03a067a_annotated.mp4` uses **`mp4v` + `esds` (MPEG-4 Part 2 Visual)** (`ftyp major=isom`, `avc1: offset=-1`, `moov` at offset `11438291`), produced by `cv2.VideoWriter_fourcc(*'mp4v')` in `backend/app/detection/pipeline.py:75`.

3. **Chrome Headless CDP Verification:**
   - Chrome `video.canPlayType('video/mp4; codecs="mp4v.20.9"')` returned `""` (unsupported), whereas `avc1.42E01E` and `avc1.64001F` returned `"probably"`.
   - Chrome browser console logged **0 JS errors** and **0 HTTP >=400 errors** (which is why failure appeared silent in DevTools Console/Network!).
   - Both `/api/download/video/...` and `/outputs/videos/...` failed inside `<video>` with:
     - `readyState: 0`, `networkState: 3` (`NETWORK_NO_SOURCE`), `videoWidth: 0`, `videoHeight: 0`
     - `error.code: 4` (`MEDIA_ERR_SRC_NOT_SUPPORTED`)
     - `error.message: "PipelineStatus::DEMUXER_ERROR_NO_SUPPORTED_STREAMS: FFmpegDemuxer: no supported streams"`
   - Re-encoding the exact annotated frames with OpenCV `cv2.VideoWriter_fourcc(*'avc1')` played immediately in Chrome (`readyState: 4`, `videoWidth: 640`, `videoHeight: 352`, `error: null`).
   - **Confirmed Root Cause:** **`mp4v` encoding is 100% responsible** for Chrome's failure (macOS QuickTime decodes MPEG-4 Part 2 natively, whereas Chrome's media pipeline dropped `mp4v` support and requires H.264 `avc1`, VP8/VP9, or AV1). Additionally, `moov` is written at the end of the file rather than `faststart` at the front, and `<video>` should target a dedicated inline streaming endpoint rather than an `attachment` download endpoint.

---

## 4. Phase 1 Test Matrix (Passed / Failed / Untested)

| Check | Target / Command | Outcome | Observed Details |
| :--- | :--- | :---: | :--- |
| Frontend TypeScript + Vite build | `npm run build` (Node 24.22.3) | **PASS** | `✓ built in 171ms` (2052 modules). *Caveat:* Built JS embeds hardcoded `autovision-ai-0xcx.onrender.com` when `VITE_API_URL` is unset. |
| Frontend linter | `npm run lint` (`oxlint`) | **PASS (14 warnings)** | 0 errors, 14 warnings (`no-unused-vars`, `App.tsx` `react/immutability`). |
| Deployment readiness suite | `backend/tests/test_deployment.py` | **PASS (`6/6`)** | Health, Vercel CORS regex, sample video info, `.txt` rejection (400), 404 handling. |
| Pipeline standalone test | `tests/test_detection_pipeline.py` | **PASS** | 30 frames of `input_video.mp4` @ `25.8 FPS`: 60 detections (`car: 55, truck: 5`), IDs `[1, 2, 3]`. |
| Academic E2E workflow test | `tests/test_academic_flow.py` | **PASS** | 905 frames in `20.8s` @ `43.5 FPS`; 11 vehicles (`Car: 11`), mean conf `64.2%`, CSV 351 bytes, video HTTP 200. |
| Built-in benchmark via Chrome UI | `http://127.0.0.1:5174` (`use_sample: true`) | **PASS (UI flow) / FAIL (`<video>` playback)** | `session_a79cabc0`: Benchmark card active, progress `30/905 -> 905/905`, CSV rows `11 == total_vehicles`. `<video>` failed with `MEDIA_ERR_SRC_NOT_SUPPORTED` (`mp4v`). |
| Different valid traffic video | `different_traffic_test.mp4` (`960x540`, `30 FPS`, `150 frames`, `0.59 MB`) | **PASS (functional) / BUG (IDs)** | Uploaded cleanly; monotonic progress `6.7% -> 100.0%`; `3.2s` @ `46.9 FPS`; 5 vehicles, mean conf `82.0%`, CSV 5 rows matched API. *Bug:* Track IDs started at `42..50` (leaked from prior session). |
| Progress & CSV consistency | Benchmark & custom runs | **PASS** | Progress percentages strictly monotonic; `len(csv_rows) == total_vehicles == sum(class_counts.values())` in all runs. |
| Empty / corrupt `.mp4` upload | 0-byte `empty.mp4` & fake `corrupt.mp4` | **FAIL** | `/api/upload` returned HTTP 200 instead of validating container; `/api/detect` failed asynchronously later. |
| Upload filename traversal | `filename="../../evil_traversal.mp4"` | **FAIL (Vuln)** | Returned HTTP 500 with raw OS filesystem path in error `detail`. |
| Arbitrary server `video_path` | `POST /api/detect` with `backend/app/main.py` | **FAIL (Vuln)** | Server accepted non-upload filesystem path and exposed open failure in session status. |
| Concurrent `/api/detect` requests | 2 simultaneous sample runs | **FAIL (Race)** | Both sessions shared singleton `pipeline.model`, interleaving frames (`2..866`) and sharing identical corrupted IDs (`7, 22..31`). |
| Mobile viewport (`375x812`) | Chrome CDP layout check on `ResultsPage` | **FAIL** | Fixed `w-64` sidebar caused `scrollWidth: 648` vs `clientWidth: 375` (`main` squeezed to `119px`). |
| `ResultsPage` 5-class check | Chrome DOM check | **FAIL** | `Bicycle` KPI card is missing (`ResultsPage contains Bicycle KPI: False`). |
| Git history secret scan | All 5 commits / 192 text blobs | **PASS** | 0 leaked secrets found. |
| Dependency vulnerabilities | `npm audit` + OSV.dev PyPI batch + `pip check` | **PASS** | 0 npm vulnerabilities, 0 PyPI CVEs in `.venv`, 0 broken requirements. |
| Apple MPS vs CPU benchmark | 60 frames `yolov8n.pt` | **PASS** | CPU: `1.45s` (`41.5 FPS`), MPS: `1.11s` (`54.3 FPS`). App currently ignores MPS. |
| Memory footprint (RSS) | `YOLOv8n` + 30 frames ByteTrack | **WARN** | `223.1 MB -> 238.5 MB (load) -> 414.7 MB (inference)` — tight against Render's 512 MB free tier. |
| Remote production tests | `test_remote_flow.py`, `test_remote_upload.py` | **UNTESTED (intentional)** | Skipped per Phase 1 rule (targets `onrender.com`). |
| Multi-class accuracy on labelled dataset | Ground-truth precision/recall | **UNTESTED** | Deferred to Phase 3 (current run misclassified `truck` detections as `Car: 11, Truck: 0`). |

---

## 5. Detailed Findings by Domain

### 5.1 Backend Security (`backend/app/main.py`)
1. **[CRITICAL] Client-Supplied Arbitrary Filesystem Path (`main.py:102, 200-206`):** `DetectionRequest.video_path` accepts any path on disk without containment checks.
2. **[HIGH] Unsanitized Upload Filename & Raw Exception Leak (`main.py:153, 174`):** `file.filename` is interpolated directly into `target_path`, causing HTTP 500 with raw paths on `../../`.
3. **[HIGH] Missing Session Isolation & Global Leaks (`main.py:91-92, 286-349`):** Public `StaticFiles` mounts (`/uploads`, `/outputs/videos`), global `/api/latest-result`, short 32-bit `session_id` with no token auth, and unvalidated `session_id` in file path construction.
4. **[HIGH] Missing Content Validation, Rate Limits, Concurrency Bounds & Cleanup (`main.py:144-278`):** Accepts 0-byte/corrupt files, unbounded `threading.Thread`, no frame/duration/resolution limits, no rate limits, no TTL cleanup.
5. **[MEDIUM] Wildcard `*.vercel.app` CORS with `allow_credentials=True` (`main.py:81-88`) & Raw Worker Exceptions (`main.py:273`).**

### 5.2 ML Pipeline (`backend/app/detection/pipeline.py`)
1. **[CRITICAL] Cross-Session & Concurrent Tracker State Corruption (`main.py:95`, `pipeline.py:103`):** Observed across user's own runs (`session_8f467fb7` IDs `1..11` -> `session_76082772` IDs `7, 12..21` -> `session_a03a067a` IDs `7, 22..31`) and our `different_traffic_test.mp4` (`42..50`), plus frame interleaving (`2..866`) under concurrency.
2. **[HIGH] First-Frame Class Locking (`pipeline.py:129-141`):** `test_detection_pipeline.py` confirmed `yolov8n.pt` detects `truck` (`5` times in first 30 frames), yet `pipeline.py` locked those tracks as `Car` on frame 1 (`Car: 11, Truck: 0`).
3. **[HIGH] `mp4v` Browser-Incompatible Output (`pipeline.py:75`):** Causes Chrome `MEDIA_ERR_SRC_NOT_SUPPORTED` (`DEMUXER_ERROR_NO_SUPPORTED_STREAMS`).
4. **[HIGH] Missing `writer.isOpened()` Check & Corrupt/Zero-Frame Video Handling (`pipeline.py:69-78`).**
5. **[MEDIUM] Implicit `tracktrack.yaml` vs Claimed ByteTrack, Ignored Apple MPS, Missing `Bicycle` in HUD (`pipeline.py:190`), and Unfiltered Short Tracks (`2`-frame track #50).**

### 5.3 Frontend (`frontend/`)
1. **[CRITICAL] Hardcoded Production Render Fallback (`api.ts:7-9`):** Defaults to `https://autovision-ai-0xcx.onrender.com` instead of local `/api` proxy when `VITE_API_URL` is unset; `frontend/.env.example` also points to a mismatched `autovision-ai-backend.onrender.com`.
2. **[HIGH] State Lost on Navigation (`App.tsx:78-83`), Overlapping Polling (`DetectionPage.tsx:57-87`), Missing `Bicycle` KPI (`ResultsPage.tsx:97-145`) & Live Counters (`DetectionPage.tsx:406-431`).**
3. **[MEDIUM] Mobile Overflow (`375px` -> `scrollWidth: 648`), Broken Drag-and-Drop Claim, `URL.createObjectURL` Leak, `<video>` Missing `onError` Fallback, Unaccurate Copy (`Python 3.13+`, `cars, buses, and trucks`), and 14 `oxlint` Warnings.**

### 5.4 Repository Cleanup & Deployment Blockers
1. **Unused Duplicate "v2" Subsystem:** `backend/app/api/`, `core/`, `database/`, `schemas/`, `services/`, `tracking/`, `analytics/`, `detection/yolo_detector.py`, and `tests/test_run_session.py`.
2. **Legacy TensorFlow 1.x Files & Dockerfiles:** `vehicle_detection_main.py`, `ssd_mobilenet_v1_coco_2018_01_28/`, `utils/`, `data/`, `protos/`, `detected_vehicles/`, `traffic_measurement.csv`, TF 1.4 `Dockerfile`, and `docker-compose.yml`.
3. **Render Free Tier Blocker:** `render.yaml` (`plan: free`, 512 MB RAM) vs measured `414.7 MB` RSS during inference on a small `640x352` video; `rootDir: backend` also isolates `input_video.mp4` and root `yolov8n.pt` (while `models/` is empty).

---

## 6. Phase 2 Security Hardening Verification (PASSED)

All Phase 2 security objectives were implemented and validated via `backend/tests/test_security.py` (37 assertions passing):
- Replaced client `video_path` with UUID-based `upload_id` and capability tokens.
- Created private session isolation with 128-bit `session_id` and `session_token`.
- Disabled public `/uploads` and `/outputs/videos` static mounts.
- Removed unauthenticated global `/api/latest-result`.
- Validated uploads with OpenCV container checks (`cv2.VideoCapture`), rejecting empty and corrupt files.
- Implemented per-IP sliding window rate limiting (`SlidingWindowRateLimiter`).
- Implemented thread-safe TTL cleanup (`cleanup_expired_artifacts`).
- Restricted CORS to explicit origins and sanitized API errors.

---

## 7. Phase 3 ML Pipeline Improvements Verification (PASSED)

All Phase 3 ML pipeline objectives were implemented and verified on the `improvement/v2` branch:
- **Tracker Isolation:** Explicit ByteTrack configuration in `bytetrack.yaml` instantiated per session. Consecutive runs reset to Track ID 1 with zero cross-session or concurrent leakage (`test_tracker_isolation.py`).
- **Browser-Compatible H.264 Faststart Output:** Replaced OpenCV `mp4v` with piped FFmpeg `libx264` (`yuv420p`, `+faststart`). Chrome CDP verified native playback (`readyState: 4`, `error: null`, active playback) in `verify_chrome_video.mjs`.
- **Confidence-Weighted Class Voting:** Replaced single-frame class locking with multi-frame observation voting supporting all 5 classes (`Car`, `Truck`, `Bus`, `Motorcycle`, `Bicycle`).
- **Hardware Acceleration:** Configurable device selection (`mps`, `cuda`, `cpu`) with auto-fallback. Apple MPS benchmarked at **114.5 Inference FPS** (1.91x faster than CPU at 60.1 FPS).
- **Pipeline Reliability:** 0-byte and corrupt files rejected immediately. Memory bounded with `gc.collect()`.
- **Structured CSV Reports:** Enhanced with observed frame counts, duration frames, and first/last timestamps.
- **Empirical Evaluation:** Documented in [ML_EVALUATION.md](./ML_EVALUATION.md) with 10-vehicle ground-truth dataset (100% recall, 100% classification accuracy, 83.3% F1 score), strictly distinguishing detection confidence (55.1%) from actual accuracy.

---

## 8. Phase 4 Frontend Improvements Verification (PASSED)

All Phase 4 frontend objectives were implemented and validated via `backend/tests/test_frontend_e2e.mjs` and documented in [FRONTEND_QA.md](./FRONTEND_QA.md):
- **API Client Configuration:** Removed hardcoded Render URL fallback; defaulted to relative `/api` routing; added request timeouts and AbortController.
- **Application State Management:** Implemented `DetectionContext` backed by `sessionStorage`; active processing preserved across navigation; session state restored upon reload.
- **Sequential Polling:** Replaced overlapping `setInterval` with non-overlapping `setTimeout` recursion.
- **5-Class Vehicle Telemetry:** Added `Bicycle` across Dashboard, Detection HUD, and Results KPI grid. Updated table columns to match the Phase 3 schema.
- **In-Browser Video Playback:** Authenticated inline streaming with `referrerpolicy="no-referrer"`; verified in Chrome CDP (`readyState: 4`, active playback).
- **Responsive Drawer:** Tested at 375px, 390px, 768px, 1024px, 1440px with **zero horizontal page overflow**.
- **Code Quality:** Resolved all 14 `oxlint` warnings (0 warnings, 0 errors); production build passing in 172ms; captured 9 desktop & mobile screenshots in `docs/screenshots/`.

---

## 9. Phase 5 Repository Cleanup Verification (PASSED)

All Phase 5 repository cleanup and hygiene objectives were implemented and verified on the `improvement/v2` branch:
- **Recovery Checkpoint:** Created Git checkpoint commit `b74b012` and local backup branch `backup/pre-phase5`.
- **Legacy Removal:** Deleted 133 unused files (TF 1.4 checkpoints in `ssd_mobilenet_v1_coco_2018_01_28/`, `utils/`, `vehicle_detection_main.py`, and duplicate "v2" subsystems).
- **Tracked Size Reduction:** Shrank tracked repository size from **43.99 MB (207 files)** down to **7.21 MB (74 files)** — an **83.6% (36.78 MB) reduction**.
- **Test Modernization:** Replaced hardcoded production URLs with configurable `AUTOVISION_TEST_URL` defaulting to localhost; added `test_integration_flow.py`; removed obsolete `test_remote_upload.py`.
- **Dependency Consolidation:** Unified and pinned `backend/requirements.txt` and root `requirements.txt`; verified zero-conflict install in clean virtual environment.
- **Modernized Containerization:** Replaced outdated TF 1.4 Dockerfile with `python:3.11-slim`, non-root user `appuser`, FFmpeg H.264 support, and modern Compose configuration.
- **Git Hygiene:** Created `.dockerignore`; updated `.gitignore` to strictly exclude `*.mp4` (while preserving `!input_video.mp4`) and preserve `docs/screenshots/`.
- **Documentation:** Modernized root `README.md` with Mermaid architecture diagram, hardware benchmarks, and quickstart instructions. Documented full cleanup details in [REPOSITORY_CLEANUP.md](./REPOSITORY_CLEANUP.md).
- **Secret Scan:** Verified 0 secrets or sensitive tokens across Git history.

---

## 10. Phase 6 Automated Testing Suite & Verification (PASSED)

All Phase 6 automated testing, benchmarking, dependency audit, and CI workflow objectives were completed and verified on the `improvement/v2` branch and documented in [TESTING.md](./TESTING.md):
- **Unified Pytest Framework:** Configured `pytest.ini` and `backend/tests/conftest.py` with marker separation (`unit`, `security`, `ml`, `integration`, `live_server`, `benchmark`, `slow`).
- **Backend Unit & Security Tests:** Added `test_unit_security_and_storage.py` (20 tests) and `test_security_regressions.py` (6 tests) covering sanitization, UUID validation, capability tokens, path containment, rate limiting, TTL cleanup, active job file protection, CORS, and `UvicornAccessSanitizer` query token redaction in `backend/app/main.py`.
- **ML & Integration Tests:** Added `test_ml_pipeline.py` (7 tests) and `test_integration_workflow.py` (3 tests) covering ByteTrack YAML, tracker isolation, confidence voting, H.264 encoder, HTTP Range streaming, and full upload-to-export lifecycle.
- **Coverage Results (`pytest-cov`):** 37 passed, 7 `live_server` deselected in 4.59s; **70% total branch+line coverage** across `backend/app` (`security.py` 77%, `pipeline.py` 71%, `main.py` 67%). Full run including `live_server` scripts passed 44/44 in 43.21s.
- **Reproducible Benchmarks:** Executed 3 measured runs + 1 warmup per device via `run_controlled_benchmark.py` (300 frames, `yolov8n.pt`, `conf=0.30`): CPU median **61.09 Inference FPS / 56.63 E2E FPS** (639.5 MB RSS); Apple MPS median **117.88 Inference FPS / 71.65 E2E FPS** (816.44 MB RSS). Results saved in `docs/benchmark_results.json`.
- **Dependency & Security Audits:** `pip check` passed with 0 broken requirements; `npm audit` passed with 0 vulnerabilities.
- **CI Workflow:** Created `.github/workflows/ci.yml` (Python 3.11 CPU backend tests + Node 24 frontend lint/build/audit). Not yet executed on GitHub Actions.
- **Frontend E2E:** `test_frontend_e2e.mjs` passed all 7 Chrome CDP stages; `oxlint` 0 warnings/0 errors; `tsc -b && vite build` passed.

---

## 11. Phase 7 Production Deployment Preparation (PASSED — Awaiting Publish Approval)

All Phase 7 deployment preparation, Linux container validation, hosting comparison, and licensing checks were completed on `improvement/v2` and documented in [DEPLOYMENT_REPORT.md](./DEPLOYMENT_REPORT.md) and [DEPLOYMENT.md](./DEPLOYMENT.md):
- **GitHub Actions CI & Linux Container Validation:** Run [#46588268777](https://github.com/Srinith074/autovision-ai/actions/runs/46588268777) passed all 3 jobs (`backend-tests`, `frontend-checks`, and `docker-validation` on `ubuntu-latest`), confirming non-root `appuser`, CPU PyTorch, FFmpeg H.264, CORS, `401` rejection, 905-frame detection, Range streaming, and CSV export inside Docker.
- **Hosting Recommendation:** **Vercel Hobby (`$0/mo`)** frontend + **Hugging Face Docker Spaces `cpu-basic` (2 vCPU, 16 GB RAM, `$0/mo`)** backend (Render/Railway free 512 MB tiers are insufficient for the measured 639.50 MB CPU peak RSS).
- **Production Configuration:** Pre-cached `yolov8n.pt` in `Dockerfile`, enabled `TRUST_PROXY_HEADERS=true` default, added `Referrer-Policy: no-referrer` in `frontend/vercel.json`, added `backend/.env.example`, and updated `render.yaml`.
- **Licensing Audit:** MIT (`LICENSE`, &copy; 2018 Ahmet Özlü) preserved; Ultralytics YOLOv8 AGPL-3.0 open-source obligations documented; `input_video.mp4` academic/portfolio provenance noted.
- **No Public Deployment Triggered:** `main` remains untouched and no public services were provisioned pending user approval.

