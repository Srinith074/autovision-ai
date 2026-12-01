# AutoVision AI
### Autonomous Vehicle Detection, Multi-Object Tracking & Traffic Analytics
**B.Tech Deep Learning Course Project & Portfolio System**

[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Ultralytics YOLOv8](https://img.shields.io/badge/AI_Vision-Ultralytics_YOLOv8-blue.svg)](https://docs.ultralytics.com)
[![PyTorch](https://img.shields.io/badge/Deep_Learning-PyTorch_2.15-ee4c2c.svg?logo=pytorch&logoColor=white)](https://pytorch.org)
[![OpenCV](https://img.shields.io/badge/Computer_Vision-OpenCV_5-red.svg?logo=opencv&logoColor=white)](https://opencv.org)
[![React 19](https://img.shields.io/badge/Frontend-React_19_+_Vite-61dafb.svg?logo=react&logoColor=black)](https://react.dev)
[![Tailwind CSS](https://img.shields.io/badge/Styling-Tailwind_CSS_v4-38bdf8.svg?logo=tailwindcss&logoColor=white)](https://tailwindcss.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)

---

## 1. Project Overview & Attribution

**AutoVision AI** is an end-to-end computer vision and traffic analytics application. It accepts traffic video streams, decodes video frames via OpenCV, executes real-time multi-class vehicle detection using a pretrained **Ultralytics YOLOv8** convolutional network, performs temporal tracking using **ByteTrack**, applies confidence-weighted temporal voting across vehicle observations, encodes streaming-ready **H.264 (yuv420p +faststart)** video with FFmpeg, and presents an interactive dark command-center dashboard built with **React 19**, **TypeScript**, and **Tailwind CSS**.

```mermaid
flowchart TD
    Client["React 19 Frontend (Vite + Tailwind CSS)"]
    API["FastAPI Backend (Security & Session Isolation)"]
    Queue["Bounded Concurrency Queue (max_concurrent=1)"]
    CV["OpenCV Frame Stream"]
    YOLO["Ultralytics YOLOv8n (PyTorch / Apple MPS)"]
    Track["ByteTrack (Isolated Session State)"]
    Voting["Confidence-Weighted Class Voting"]
    FFmpeg["FFmpeg Pipe (H.264 / yuv420p / +faststart)"]
    Store["Ephemeral Storage (1hr TTL Auto-Cleanup)"]

    Client -->|"POST /api/upload (Video Validation)"| API
    Client -->|"POST /api/detect (Capability Token)"| API
    API --> Queue
    Queue --> CV
    CV --> YOLO
    YOLO --> Track
    Track --> Voting
    Voting --> FFmpeg
    FFmpeg --> Store
    Store -->|"Range-Stream Video & Export CSV"| Client
```

### Academic Lineage & MIT License Attribution
This project modernizes and builds upon the open-source research foundation:
* **Original Repository:** [vehicle_counting_tensorflow](https://github.com/ahmetozlu/vehicle_counting_tensorflow) by **Ahmet Özlü** (2018).
* **Original License:** MIT License (retained in full in [`LICENSE`](./LICENSE)).
* **Architectural Evolution:**
  * **Deep Learning Engine:** Upgraded from legacy TensorFlow 1.4 frozen graphs (`ssd_mobilenet_v1_coco_2018_01_28`) to an ultra-lean, multi-class **Ultralytics YOLOv8n** PyTorch pipeline (~6.2 MB).
  * **Multi-Object Tracking:** Migrated from frame-to-frame pixel heuristics to state-of-the-art **ByteTrack** association, resolving tracklets through Kalman filtering and low-confidence detection matching.
  * **Video Delivery:** Replaced raw `mp4v` codec files (unsupported in web browsers) with streaming-ready **FFmpeg H.264** video streams playable across Chrome, Safari, Firefox, and mobile viewports.
  * **Architecture & Security:** Replaced legacy desktop scripts with asynchronous **FastAPI** microservices featuring capability-token session isolation, bounded concurrency, rate limiting, and an interactive **React 19** dark dashboard.

---

## 2. Key Features

- **Multi-Class Vehicle Classification:** Full support for 5 standard vehicle classes:
  - 🚗 **Car** (COCO #2)
  - 🚚 **Truck** (COCO #7)
  - 🚌 **Bus** (COCO #5)
  - 🏍️ **Motorcycle** (COCO #3)
  - 🚲 **Bicycle** (COCO #1)
- **Confidence-Weighted Class Voting:** Eliminates single-frame classification flicker (such as SUVs transiently misclassified as trucks) by accumulating softmax confidence distributions across all frames a vehicle is tracked.
- **Tracker Session Isolation:** Every detection session receives an independent `BYTETracker` instance with freshly initialized Kalman filter state, preventing track ID leakage or cross-talk between user requests.
- **Browser-Native Video Playback:** Hardware-accelerated H.264 video encoding with standard `yuv420p` chroma subsampling and `+faststart` MP4 metadata interleaving for instant start without waiting for the full file to download.
- **Enterprise Security Hardening:**
  - Cryptographic upload IDs and capability tokens (`X-Session-Token`).
  - Strict CORS origin whitelisting (preventing arbitrary origin credential capture).
  - Sliding-window in-memory rate limiting (IP & endpoint tiers).
  - Ephemeral storage with automated background TTL garbage collection (1-hour expiry).
  - Path traversal defense (`sanitize_display_filename`) preventing directory boundary escalation.
  - Video stream integrity verification (validating resolution, duration, frame count, and codec headers before processing).
- **Responsive Command-Center UI:** Dark theme, collapsible mobile drawer, live polling with sequential timers, in-flight navigation retention, and session restoration after page refresh.

---

## 3. Reproducible Hardware Benchmark Comparison

Controlled multi-run benchmarks conducted via `backend/tests/run_controlled_benchmark.py` (`input_video.mp4`, 300 frames/run, 50-frame warmup, 3 measured runs per device, `yolov8n.pt`, `conf=0.30`):

| Metric | CPU (ARM64) Median [Min–Max] | Apple Silicon GPU (MPS) Median [Min–Max] | Improvement |
| :--- | :--- | :--- | :--- |
| **Inference-Only FPS** | 61.09 FPS [59.77–61.50] | **117.88 FPS** [117.33–118.19] | **1.93x faster** |
| **End-to-End Processing FPS** | 56.63 FPS [53.78–56.88] | **71.65 FPS** [66.66–91.83] | **1.27x faster** |
| **Duration (300 frames)** | 5.30 s [5.27–5.58] | **4.19 s** [3.27–4.50] | **20.9% reduction** |
| **Peak Process RSS Memory** | 639.50 MB | 816.44 MB | Fits in $\ge$ 1 GB RAM tiers |
| **Model Weight Size** | 6.2 MB (`yolov8n.pt`) | 6.2 MB (`yolov8n.pt`) | Singleton instance |

> [!NOTE]
> *End-to-End FPS* includes OpenCV frame decoding, YOLOv8 inference, ByteTrack association, HUD rendering, and FFmpeg H.264 video compression via subprocess pipe. Full methodology and logs are in [`TESTING.md`](./TESTING.md) and [`ML_EVALUATION.md`](./ML_EVALUATION.md).

---

## 4. Empirical Evaluation & Detection Metrics

AutoVision AI strictly distinguishes between **mean detection confidence** and **ground-truth accuracy**:

- **Full Benchmark Dataset:** `input_video.mp4` (905 frames, 37.69s, 24.0 FPS).
- **Mean Detection Confidence:** **55.1%** across all detected vehicle bounding boxes (`conf >= 0.30`).
- **Full-Clip Output:** 36 unique tracked trajectories (`Car`: 36).
- **Preliminary 120-Frame Manual Ground-Truth Evaluation:**
  - **Ground-Truth Physical Vehicles:** **10** physical vehicles manually catalogued in frames 1–120.
  - **Predicted Unique Tracks:** **14** tracks (`40.0%` counting overestimation caused by 4 horizon fragmentations at far distance `y ≈ 90–105px`).
  - **Track Recall:** 100.0% (10/10 physical vehicles tracked) | **Track Precision:** 71.4% (10/14 trajectories) | **F1 Score:** 0.833.
  - *Note:* Multi-class ground-truth validation across `Truck`, `Bus`, `Motorcycle`, and `Bicycle` remains preliminary as the benchmark clip contains `Car` instances only. See [`ML_EVALUATION.md`](./ML_EVALUATION.md) for the complete manual annotation roster.

---

## 5. Technology Stack

### Backend
- **Framework:** FastAPI (Python 3.11+)
- **Server:** Uvicorn (Single-worker bounded concurrency model)
- **Computer Vision:** OpenCV (`opencv-python-headless`), PyTorch 2.15+
- **Model:** Ultralytics YOLOv8n (nano weights)
- **Tracker:** ByteTrack (`lapx` linear assignment solver)
- **Video Encoder:** FFmpeg (`libx264`, `yuv420p`, `+faststart`) via `imageio-ffmpeg`

### Frontend
- **Framework:** React 19 SPA
- **Build Tool:** Vite 6
- **Language:** TypeScript 5.8
- **Styling:** Tailwind CSS v4
- **Icons:** Lucide React

---

## 6. Repository Layout

```
autovision-ai/
├── backend/
│   ├── app/
│   │   ├── detection/
│   │   │   ├── pipeline.py         # YOLOv8 inference, ByteTrack & H.264 encoder
│   │   │   └── bytetrack.yaml      # ByteTrack tracker hyperparameter configuration
│   │   ├── main.py                 # FastAPI microservice & REST endpoints
│   │   └── security.py             # Capability tokens, rate limiter & sanitization
│   ├── tests/
│   │   ├── test_security.py        # In-process TestClient security test suite
│   │   ├── test_tracker_isolation.py # Multi-session tracker isolation & concurrency
│   │   ├── test_device_benchmark.py  # Hardware benchmarking & pipeline reliability
│   │   ├── test_deployment.py      # Production deployment verification
│   │   ├── test_integration_flow.py # End-to-end integration & token test
│   │   └── test_frontend_e2e.mjs   # Chrome DevTools E2E verification
│   └── requirements.txt            # Pinned backend dependencies
├── frontend/
│   ├── src/
│   │   ├── components/             # Navbar, Sidebar, Layout
│   │   ├── context/                # DetectionContext & state persistence
│   │   ├── pages/                  # Dashboard, Detection, Results, About
│   │   ├── services/api.ts         # REST client with AbortController support
│   │   └── types/                  # TypeScript interface contracts
│   ├── package.json
│   └── vite.config.ts
├── docs/
│   └── screenshots/                # Verified responsive dashboard screenshots
├── input_video.mp4                 # Ahmet Özlü benchmark highway video
├── Dockerfile                      # Production slim container with non-root user
├── docker-compose.yml              # Local containerized orchestration
├── LICENSE                         # MIT License (c) 2018 Ahmet Özlü
└── README.md                       # Master documentation
```

---

## 7. Local Quickstart Guide

### Prerequisites
- Python 3.11+
- Node.js 20+ (Node.js 24 LTS recommended)
- FFmpeg (installed or provided automatically via `imageio-ffmpeg`)

### Step 1: Backend Setup
```bash
# Clone the repository
git clone https://github.com/Srinith074/autovision-ai.git
cd autovision-ai

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r backend/requirements.txt

# Start backend server
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```
Backend will be live at `http://127.0.0.1:8000` (Interactive Swagger Docs: `http://127.0.0.1:8000/docs`).

### Step 2: Frontend Setup
In a new terminal:
```bash
cd frontend

# Install Node dependencies
npm install

# Start Vite dev server
npm run dev
```
Open your browser at `http://localhost:5173`.

---

## 8. Docker Deployment

A lightweight, secure `Dockerfile` is provided using `python:3.11-slim`, CPU-optimized PyTorch, and a non-root system user (`appuser`):

```bash
# Build and run using Docker Compose
docker compose up --build
```
The backend container starts on port `8000` with automated healthchecks configured at `/api/health`.

---

## 9. Test Suites

AutoVision AI features automated unit, security, integration, and ML regression test suites:

```bash
# Security & path traversal tests
python backend/tests/test_security.py

# Multi-session tracker isolation & concurrency tests
python backend/tests/test_tracker_isolation.py

# Hardware benchmark (CPU vs MPS) & edge case tests
python backend/tests/test_device_benchmark.py

# Full API integration flow test (requires running backend)
python backend/tests/test_integration_flow.py

# Frontend E2E browser verification
node backend/tests/test_frontend_e2e.mjs
```

---

## 10. License & Credits

- **Original Project:** [vehicle_counting_tensorflow](https://github.com/ahmetozlu/vehicle_counting_tensorflow) &copy; 2018 **Ahmet Özlü**
- **Modernized & Hardened Implementation:** &copy; 2026 AutoVision AI Contributors
- **Application License:** [MIT License](./LICENSE)
- **YOLOv8 Dependency Notice:** Uses `ultralytics` (`yolov8n.pt`), which is licensed under **AGPL-3.0** by default. Open-source public portfolio deployment is compliant under AGPL-3.0 with full source code disclosure; commercial closed-source redistribution requires an Ultralytics Enterprise License.
- **Deployment Guide:** See [`DEPLOYMENT.md`](./DEPLOYMENT.md) and [`DEPLOYMENT_REPORT.md`](./DEPLOYMENT_REPORT.md) for the verified **Vercel + Hugging Face Docker Spaces (`$0/month`)** setup.
