# AutoVision AI — Testing & Verification Report (Phase 6)

**Test Suite Version:** 1.0.0 (`improvement/v2`)  
**Python Environment:** Python 3.11.15, pytest 9.2.0, pytest-cov 7.1.0  
**Frontend Environment:** Node.js v24.22.3, TypeScript 5.8, oxlint, Vite 8.3.5  

---

## 1. Test Architecture

AutoVision AI utilizes a stratified testing architecture configured via [`pytest.ini`](./pytest.ini) and [`backend/tests/conftest.py`](./backend/tests/conftest.py) with strict marker isolation:

- **`unit` (`backend/tests/test_unit_security_and_storage.py`):** Fast, isolated unit tests covering filename sanitization, UUID format checks, path containment, capability tokens, video metadata limits, sliding-window rate limiting, TTL cleanup, active job file protection, and device fallback.
- **`security` (`backend/tests/test_security_regressions.py`):** Security regression suite verifying arbitrary server `video_path` rejection, path traversal prevention, strict session isolation, prohibition of public static routes, CORS origin enforcement, and Uvicorn access log token scrubbing (`UvicornAccessSanitizer`).
- **`ml` (`backend/tests/test_ml_pipeline.py`):** Machine learning pipeline tests validating ByteTrack configuration YAML, sequential & concurrent tracker isolation, confidence-weighted class voting, H.264 FFmpeg encoding, and zero-frame error handling.
- **`integration` (`backend/tests/test_integration_workflow.py`):** End-to-end API workflow tests verifying healthcheck, custom video upload, detection polling, results retrieval, CSV export, HTTP Range video streaming, and benchmark sample processing.
- **`benchmark` (`backend/tests/run_controlled_benchmark.py`):** Multi-run controlled performance benchmark comparing CPU vs Apple Silicon MPS (excluded from default `pytest` runs via `addopts = -m "not (benchmark or slow)"`).
- **Frontend E2E (`backend/tests/test_frontend_e2e.mjs`):** Chrome DevTools Protocol (CDP) end-to-end verification across 5 responsive viewports (375px–1440px), mobile drawer accessibility, in-flight navigation, native H.264 `<video>` playback, and `sessionStorage` reload restoration.

---

## 2. Standard Execution Commands

```bash
# Run standard backend suite (unit, security, ML, integration) with branch coverage
.venv/bin/pytest --cov=backend/app --cov-report=term-missing --cov-branch

# Run live-server integration scripts (requires backend running on 127.0.0.1:8000)
.venv/bin/pytest -m live_server

# Run frontend static analysis & production build
cd frontend && npm run lint && npm run build

# Run frontend E2E browser suite (requires running backend on 8000, frontend on 5174, Chrome CDP on 9222)
node backend/tests/test_frontend_e2e.mjs

# Run controlled multi-run hardware benchmark (CPU vs MPS)
.venv/bin/python backend/tests/run_controlled_benchmark.py
```

---

## 3. Actual Test & Coverage Results

### 3.1 Pytest Suite Results
- **Default CI Suite (`pytest --cov=backend/app --cov-report=term-missing --cov-branch`):**
  - **Tests Collected:** 44 total (37 selected, 7 `live_server` deselected)
  - **Passed:** **37 (100% of selected)**
  - **Failed:** 0
  - **Skipped:** 0
  - **Execution Duration:** 4.59 seconds
- **Full Suite Including Live-Server Scripts (`pytest -m ""` with local Uvicorn on port 8000):**
  - **Passed:** **44 / 44** in 43.21 seconds

### 3.2 Branch & Line Coverage Report (`pytest-cov` on Default Suite)
| Module | Statements | Missed | Branches | Partial | Total Coverage |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `backend/app/security.py` | 102 | 18 | 44 | 8 | **77%** |
| `backend/app/detection/pipeline.py` | 278 | 68 | 96 | 23 | **71%** |
| `backend/app/main.py` | 352 | 93 | 106 | 29 | **67%** |
| **TOTAL** | **732** | **179** | **246** | **60** | **70%** |

*Uncovered Critical Paths Noted:*
- `main.py` lines 169–180 (lifespan background cleanup loop waiting on shutdown event) and lines 569–578 (exception handler inside background detection worker thread).
- `pipeline.py` lines 162–181 (`cv2_fallback` writer when FFmpeg binary is unavailable) and lines 188–196 (BrokenPipeError recovery during FFmpeg pipe failure).
- `security.py` lines 64–69 (`X-Forwarded-For` proxy header parsing when `TRUST_PROXY=true`).

### 3.3 Frontend Verification Results
- **Linter (`oxlint`):** 0 warnings, 0 errors across 14 source files.
- **TypeScript & Vite Build (`tsc -b && vite build`):** 0 errors; built in 179 ms.
- **Security Audit (`npm audit`):** 0 vulnerabilities found.
- **Python Dependency Check (`pip check`):** No broken requirements found.
- **Chrome E2E Suite (`test_frontend_e2e.mjs`):** All 7 stages passed:
  - 0 horizontal overflow across 375px, 390px, 768px, 1024px, and 1440px viewports.
  - Collapsible mobile drawer verified.
  - Native H.264 playback verified (`readyState: 4`, `error: null`, playback advancing).
  - Session restoration after browser reload verified (`true`).

---

## 4. Reproducible Performance Benchmark Summary

Executed via `backend/tests/run_controlled_benchmark.py` (3 measured runs of 300 frames following 50-frame warmup, `yolov8n.pt`, `conf=0.30`):

| Metric | CPU (ARM64) Median [Min–Max] | Apple MPS Median [Min–Max] |
| :--- | :--- | :--- |
| **Inference-Only FPS** | **61.09 FPS** [59.77–61.50] | **117.88 FPS** [117.33–118.19] |
| **End-to-End FPS** | **56.63 FPS** [53.78–56.88] | **71.65 FPS** [66.66–91.83] |
| **Peak Process RSS** | 639.50 MB | 816.44 MB |

---

## 5. Continuous Integration Workflow

Created [`.github/workflows/ci.yml`](./.github/workflows/ci.yml) configured for `push` and `pull_request` on `main` and `improvement/v2`:
- **`backend-tests` job:** Sets up Python 3.11, installs FFmpeg, installs CPU PyTorch wheels + `backend/requirements.txt`, validates `pip check`, and runs `pytest --cov=backend/app`.
- **`frontend-checks` job:** Sets up Node.js 24 LTS, runs `npm ci`, `npm run lint`, `npm run build`, and `npm audit --audit-level=high`.
- *Note:* Heavy hardware benchmarks and Chrome CDP browser E2E suites are intentionally excluded from automated CI triggers to keep runs fast and deterministic. The workflow is saved locally and has **not** been pushed or executed on GitHub Actions yet.

---

## 6. Known Limitations & Remaining Deployment Blockers

1. **Docker Build Not Executed Locally:** Docker daemon is not installed in the local macOS environment (`docker not found`), so the updated `Dockerfile` and `docker-compose.yml` have not been built or runtime-tested in a container yet.
2. **Memory Footprint vs Free Cloud Tiers:** Measured peak RSS on CPU is **~639.5 MB** (and ~816 MB on MPS) when loading PyTorch + YOLOv8n + OpenCV. This exceeds Render's 512 MB Free Tier RAM limit and will trigger Out-Of-Memory (OOM) kills on 512 MB instances unless deployed on a $\ge$ 1 GB–2 GB RAM tier (e.g., Render Starter/Standard, Railway, or Hugging Face Spaces 16 GB Free Tier).
3. **In-Memory Session Store:** Sessions and rate limiter counters are stored in-memory within a single Uvicorn worker (`--workers 1`). Horizontal scaling across multiple workers would require external Redis state.
4. **Preliminary Ground-Truth Scope:** Manual ground-truth verification covers a 120-frame highway clip containing only `Car` instances (10 physical cars $\rightarrow$ 14 predicted tracks due to 40% horizon fragmentation). Multi-class ground-truth validation across `Truck`, `Bus`, `Motorcycle`, and `Bicycle` remains preliminary.
