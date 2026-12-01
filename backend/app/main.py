"""
AutoVision AI - FastAPI Backend Server
Autonomous Vehicle Detection Using Deep Learning
Hardened for public portfolio hosting with upload validation, private session
isolation, bounded concurrency, rate limiting, and automatic TTL cleanup.
"""
import logging
import os
import re
import secrets
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

import torch
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

# Ensure backend directory is in sys.path so 'app' is always resolvable
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.detection.pipeline import DetectionPipeline
from app.security import (
    SlidingWindowRateLimiter,
    ensure_within_directory,
    extract_client_ip,
    sanitize_display_filename,
    validate_prefixed_id,
    validate_video_file,
    verify_capability_token,
)

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("autovision.api")


class UvicornAccessSanitizer(logging.Filter):
    """Filter out capability tokens from Uvicorn access log query strings."""
    TOKEN_QUERY_PATTERN = re.compile(r"([?&]token=)[^& \t\n\r]+")

    def filter(self, record: logging.LogRecord) -> bool:
        if record.args and len(record.args) >= 3:
            args_list = list(record.args)
            if isinstance(args_list[2], str):
                args_list[2] = self.TOKEN_QUERY_PATTERN.sub(r"\1[REDACTED]", args_list[2])
                record.args = tuple(args_list)
        return True


logging.getLogger("uvicorn.access").addFilter(UvicornAccessSanitizer())

# Dynamically resolve project root directory
FILE_PARENT3 = Path(__file__).resolve().parent.parent.parent
FILE_PARENT2 = Path(__file__).resolve().parent.parent
CWD = Path.cwd().resolve()

if (FILE_PARENT3 / "input_video.mp4").exists():
    BASE_DIR = FILE_PARENT3
elif (FILE_PARENT2 / "input_video.mp4").exists():
    BASE_DIR = FILE_PARENT2
elif (CWD / "input_video.mp4").exists():
    BASE_DIR = CWD
else:
    BASE_DIR = FILE_PARENT3

UPLOADS_DIR = BASE_DIR / "uploads"
OUTPUTS_DIR = BASE_DIR / "outputs" / "videos"
REPORTS_DIR = BASE_DIR / "reports"
MODELS_DIR = BASE_DIR / "models"
SAMPLE_VIDEO_PATH = BASE_DIR / "input_video.mp4"

# Environment Configurations
PORT = int(os.environ.get("PORT", "8000"))
HOST = os.environ.get("HOST", "0.0.0.0")
MODEL_PATH = os.environ.get("MODEL_PATH", str(MODELS_DIR / "yolov8n.pt"))
MAX_UPLOAD_SIZE_MB = max(1, int(os.environ.get("MAX_UPLOAD_SIZE_MB", "250")))
MAX_VIDEO_DURATION_SEC = max(5, int(os.environ.get("MAX_VIDEO_DURATION_SEC", "300")))
MAX_VIDEO_FRAMES = max(30, int(os.environ.get("MAX_VIDEO_FRAMES", "9000")))
MAX_VIDEO_WIDTH = max(320, int(os.environ.get("MAX_VIDEO_WIDTH", "3840")))
MAX_VIDEO_HEIGHT = max(240, int(os.environ.get("MAX_VIDEO_HEIGHT", "2160")))
MAX_CONCURRENT_JOBS = max(1, int(os.environ.get("MAX_CONCURRENT_JOBS", "1")))
MAX_QUEUED_JOBS = max(0, int(os.environ.get("MAX_QUEUED_JOBS", "3")))
FILE_TTL_SECONDS = max(60, int(os.environ.get("FILE_TTL_SECONDS", "1800")))
CLEANUP_INTERVAL_SECONDS = max(15, int(os.environ.get("CLEANUP_INTERVAL_SECONDS", "60")))
MAX_STORED_SESSIONS = max(10, int(os.environ.get("MAX_STORED_SESSIONS", "50")))
RATE_LIMIT_WINDOW_SEC = max(1, int(os.environ.get("RATE_LIMIT_WINDOW_SEC", "60")))
RATE_LIMIT_UPLOAD_PER_MIN = max(1, int(os.environ.get("RATE_LIMIT_UPLOAD_PER_MIN", "15")))
RATE_LIMIT_DETECT_PER_MIN = max(1, int(os.environ.get("RATE_LIMIT_DETECT_PER_MIN", "10")))
TRUST_PROXY_HEADERS = os.environ.get("TRUST_PROXY_HEADERS", "false").lower() == "true"
ALLOWED_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv"}

for directory in [UPLOADS_DIR, OUTPUTS_DIR, REPORTS_DIR, MODELS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# Detection Engine Singleton
pipeline = DetectionPipeline(model_path=MODEL_PATH)

# Thread-safe registries and concurrency controls
state_lock = threading.Lock()
uploads_registry: Dict[str, Dict[str, Any]] = {}
sessions: Dict[str, Dict[str, Any]] = {}
active_upload_refs: Dict[str, int] = {}
pending_jobs_count = 0

rate_limiter = SlidingWindowRateLimiter(window_seconds=RATE_LIMIT_WINDOW_SEC)
processing_executor = ThreadPoolExecutor(
    max_workers=MAX_CONCURRENT_JOBS,
    thread_name_prefix="autovision-worker",
)


def _delete_session_files_locked(session_id: str) -> None:
    """Delete annotated output video and CSV report for an expired/evicted session."""
    for target in (
        OUTPUTS_DIR / f"{session_id}_annotated.mp4",
        REPORTS_DIR / f"{session_id}_report.csv",
    ):
        try:
            target.unlink(missing_ok=True)
        except OSError:
            logger.warning("Failed to delete expired artifact for session %s", session_id)


def cleanup_expired_artifacts(ttl_seconds: int = FILE_TTL_SECONDS) -> Dict[str, int]:
    """
    Remove expired uploads, sessions, outputs, and orphaned temporary files.
    Safe to invoke periodically or directly from automated tests.
    """
    now = time.time()
    removed_uploads = 0
    removed_sessions = 0
    removed_orphans = 0

    with state_lock:
        expired_uploads = [
            uid for uid, meta in uploads_registry.items()
            if (now - meta["created_at"] > ttl_seconds) and active_upload_refs.get(uid, 0) == 0
        ]
        for uid in expired_uploads:
            meta = uploads_registry.pop(uid)
            Path(meta["path"]).unlink(missing_ok=True)
            removed_uploads += 1

        expired_sessions = [
            sid for sid, sess in sessions.items()
            if sess["status"] in ("completed", "failed")
            and (now - sess.get("updated_at", sess["created_at"]) > ttl_seconds)
        ]
        for sid in expired_sessions:
            sessions.pop(sid, None)
            _delete_session_files_locked(sid)
            removed_sessions += 1

        # Enforce max stored completed/failed sessions to cap memory and disk usage
        if len(sessions) > MAX_STORED_SESSIONS:
            evictable = sorted(
                (
                    (sess.get("updated_at", sess["created_at"]), sid)
                    for sid, sess in sessions.items()
                    if sess["status"] in ("completed", "failed")
                )
            )
            excess = len(sessions) - MAX_STORED_SESSIONS
            for _, sid in evictable[:excess]:
                sessions.pop(sid, None)
                _delete_session_files_locked(sid)
                removed_sessions += 1

        tracked_upload_paths = {str(Path(m["path"]).resolve()) for m in uploads_registry.values()}
        tracked_session_ids = set(sessions.keys())

    # Sweep orphaned runtime files left behind from crashes/restarts
    for directory, kind in ((UPLOADS_DIR, "upload"), (OUTPUTS_DIR, "video"), (REPORTS_DIR, "report")):
        if not directory.exists():
            continue
        for item in directory.iterdir():
            if not item.is_file() or item.name == ".gitkeep":
                continue
            try:
                age = now - item.stat().st_mtime
                if age <= ttl_seconds:
                    continue
                if kind == "upload" and str(item.resolve()) in tracked_upload_paths:
                    continue
                if kind in ("video", "report"):
                    prefix = item.name.split("_annotated.")[0].split("_report.")[0]
                    if prefix in tracked_session_ids:
                        continue
                item.unlink(missing_ok=True)
                removed_orphans += 1
            except OSError:
                continue

    return {
        "removed_uploads": removed_uploads,
        "removed_sessions": removed_sessions,
        "removed_orphans": removed_orphans,
    }


def _cleanup_loop(stop_event: threading.Event) -> None:
    while not stop_event.wait(CLEANUP_INTERVAL_SECONDS):
        try:
            cleanup_expired_artifacts()
        except Exception:
            logger.exception("Periodic artifact cleanup failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    stop_event = threading.Event()
    cleanup_thread = threading.Thread(
        target=_cleanup_loop,
        args=(stop_event,),
        daemon=True,
        name="autovision-cleanup",
    )
    cleanup_thread.start()
    try:
        yield
    finally:
        stop_event.set()
        processing_executor.shutdown(wait=False)


app = FastAPI(
    title="AutoVision AI - Autonomous Vehicle Detection API",
    description="Deep learning vehicle detection and tracking system powered by YOLOv8.",
    version="1.1.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    """Return concise validation errors without exposing internal paths or code."""
    fields = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
        msg = err.get("msg", "Invalid input")
        fields.append(f"{loc}: {msg}" if loc else msg)
    detail = "; ".join(fields) if fields else "Invalid request payload."
    return JSONResponse(status_code=422, content={"detail": detail})


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    """Log full traceback internally and return a sanitized 500 error."""
    logger.exception("Unhandled API exception: %s", type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "An internal server error occurred."})


def _build_allowed_origins() -> list[str]:
    origins: list[str] = []
    if os.environ.get("AUTOVISION_ENV", "development").lower() != "production":
        origins.extend([
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ])
    raw_origins = os.environ.get("ALLOWED_ORIGINS", "").strip()
    if raw_origins:
        for origin in raw_origins.split(","):
            clean_origin = origin.strip().rstrip("/")
            if clean_origin and clean_origin != "*" and clean_origin not in origins:
                origins.append(clean_origin)
    return origins


app.add_middleware(
    CORSMiddleware,
    allow_origins=_build_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-Session-Token"],
)


class DetectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: Optional[str] = None
    upload_token: Optional[str] = None
    use_sample: bool = False
    conf_threshold: float = Field(0.30, ge=0.10, le=0.90)


def _public_session_view(record: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of session state stripped of internal tokens and timestamps."""
    return {
        k: v for k, v in record.items()
        if k not in ("token", "created_at", "updated_at")
    }


def _authorize_session(
    session_id: str,
    request: Request,
    token_query: Optional[str] = None,
) -> Dict[str, Any]:
    validate_prefixed_id(session_id, "session")
    with state_lock:
        record = sessions.get(session_id)
        if not record:
            raise HTTPException(
                status_code=404,
                detail="Session not found or expired.",
            )
        expected_token = record["token"]
        snapshot = _public_session_view(record)

    provided_token = request.headers.get("x-session-token") or token_query
    verify_capability_token(provided_token, expected_token)
    return snapshot


@app.get("/api/health")
def get_health():
    """Health check endpoint reporting compute device, model status, and limits."""
    return {
        "status": "online",
        "system": "AutoVision AI",
        "version": "1.1.0",
        "timestamp": time.time(),
        "compute_device": pipeline.device_label,
        "device": pipeline.device,
        "model_loaded": pipeline.model is not None,
        "max_upload_size_mb": MAX_UPLOAD_SIZE_MB,
        "max_video_duration_sec": MAX_VIDEO_DURATION_SEC,
        "storage": {
            "ephemeral": True,
            "uploads_ready": UPLOADS_DIR.exists(),
            "outputs_ready": OUTPUTS_DIR.exists(),
        },
        "sample_video_available": SAMPLE_VIDEO_PATH.exists(),
    }


@app.get("/api/sample-video")
def get_sample_video():
    if not SAMPLE_VIDEO_PATH.exists():
        raise HTTPException(
            status_code=404,
            detail="Benchmark sample video is not available on this server.",
        )
    size_mb = round(SAMPLE_VIDEO_PATH.stat().st_size / (1024 * 1024), 2)
    return {
        "filename": "input_video.mp4",
        "size_mb": size_mb,
        "description": "Benchmark Highway Traffic Video",
    }


@app.post("/api/upload")
async def upload_video(request: Request, file: UploadFile = File(...)):
    client_ip = extract_client_ip(request, trust_proxy=TRUST_PROXY_HEADERS)
    rate_limiter.check_and_record("upload", client_ip, RATE_LIMIT_UPLOAD_PER_MIN)

    display_name = sanitize_display_filename(file.filename)
    ext = Path(display_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid format '{ext}'. Supported formats: {', '.join(sorted(ALLOWED_EXTENSIONS)).upper()}.",
        )

    upload_id = f"up_{uuid.uuid4().hex}"
    upload_token = secrets.token_urlsafe(24)
    target_path = ensure_within_directory(UPLOADS_DIR / f"{upload_id}{ext}", UPLOADS_DIR)

    max_bytes = MAX_UPLOAD_SIZE_MB * 1024 * 1024
    total_written = 0

    try:
        with open(target_path, "wb") as buffer:
            while chunk := await file.read(1024 * 1024):
                total_written += len(chunk)
                if total_written > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds maximum allowed upload limit of {MAX_UPLOAD_SIZE_MB}MB.",
                    )
                buffer.write(chunk)

        if total_written == 0:
            raise HTTPException(status_code=400, detail="Uploaded video file is empty.")

        video_meta = validate_video_file(
            target_path,
            max_duration_sec=MAX_VIDEO_DURATION_SEC,
            max_frames=MAX_VIDEO_FRAMES,
            max_width=MAX_VIDEO_WIDTH,
            max_height=MAX_VIDEO_HEIGHT,
        )
    except HTTPException:
        target_path.unlink(missing_ok=True)
        raise
    except Exception:
        target_path.unlink(missing_ok=True)
        logger.exception("Unexpected upload error for upload_id=%s", upload_id)
        raise HTTPException(status_code=500, detail="Failed to store uploaded video.")

    size_mb = round(total_written / (1024 * 1024), 2)
    with state_lock:
        uploads_registry[upload_id] = {
            "upload_id": upload_id,
            "token": upload_token,
            "path": str(target_path),
            "original_name": display_name,
            "size_mb": size_mb,
            "created_at": time.time(),
            **video_meta,
        }

    return {
        "success": True,
        "upload_id": upload_id,
        "upload_token": upload_token,
        "original_name": display_name,
        "size_mb": size_mb,
        "duration_seconds": video_meta["duration_seconds"],
        "resolution": f"{video_meta['width']}x{video_meta['height']}",
    }


def _resolve_detection_source(req: DetectionRequest) -> tuple[str, str, Optional[str]]:
    """Resolve and authorize either the sample video or a validated upload_id."""
    if req.use_sample:
        if not SAMPLE_VIDEO_PATH.exists():
            raise HTTPException(
                status_code=400,
                detail="Benchmark sample video is not available on this server.",
            )
        return str(SAMPLE_VIDEO_PATH), "input_video.mp4 (Benchmark Sample)", None

    if not req.upload_id:
        raise HTTPException(
            status_code=400,
            detail="An upload_id is required unless use_sample is true.",
        )

    validate_prefixed_id(req.upload_id, "up")
    with state_lock:
        upload_entry = uploads_registry.get(req.upload_id)
        if not upload_entry:
            raise HTTPException(
                status_code=404,
                detail="Uploaded video not found or expired. Please upload again.",
            )
        expected_token = upload_entry["token"]
        raw_path = Path(upload_entry["path"])
        source_name = upload_entry["original_name"]

    verify_capability_token(req.upload_token, expected_token)
    safe_path = ensure_within_directory(raw_path, UPLOADS_DIR)
    if not safe_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Uploaded video file is no longer available. Please upload again.",
        )
    return str(safe_path), source_name, req.upload_id


@app.post("/api/detect")
def start_detection(request: Request, req: DetectionRequest):
    global pending_jobs_count

    client_ip = extract_client_ip(request, trust_proxy=TRUST_PROXY_HEADERS)
    rate_limiter.check_and_record("detect", client_ip, RATE_LIMIT_DETECT_PER_MIN)

    input_path, source_name, bound_upload_id = _resolve_detection_source(req)

    session_id = f"session_{uuid.uuid4().hex}"
    session_token = secrets.token_urlsafe(24)
    out_video_path = ensure_within_directory(OUTPUTS_DIR / f"{session_id}_annotated.mp4", OUTPUTS_DIR)
    out_csv_path = ensure_within_directory(REPORTS_DIR / f"{session_id}_report.csv", REPORTS_DIR)

    max_pending = MAX_CONCURRENT_JOBS + MAX_QUEUED_JOBS
    now = time.time()

    with state_lock:
        if pending_jobs_count >= max_pending:
            raise HTTPException(
                status_code=429,
                detail="Server processing queue is full. Please try again shortly.",
                headers={"Retry-After": "10"},
            )
        pending_jobs_count += 1
        if bound_upload_id:
            active_upload_refs[bound_upload_id] = active_upload_refs.get(bound_upload_id, 0) + 1

        sessions[session_id] = {
            "session_id": session_id,
            "token": session_token,
            "source_name": source_name,
            "status": "processing",
            "progress_percent": 0.0,
            "processed_frames": 0,
            "total_frames": 0,
            "current_fps": 0.0,
            "total_vehicles": 0,
            "class_counts": {"Car": 0, "Truck": 0, "Bus": 0, "Motorcycle": 0, "Bicycle": 0},
            "mean_confidence": 0.0,
            "duration_seconds": 0.0,
            "video_url": f"/api/stream/video/{session_id}",
            "csv_url": f"/api/download/csv/{session_id}",
            "tracked_vehicles": [],
            "error": None,
            "created_at": now,
            "updated_at": now,
        }

    def worker():
        global pending_jobs_count
        try:
            def on_progress(p: Dict[str, Any]):
                with state_lock:
                    if session_id not in sessions:
                        return
                    sessions[session_id].update({
                        "processed_frames": p["processed_frames"],
                        "total_frames": p["total_frames"],
                        "progress_percent": p["progress_percent"],
                        "current_fps": p["current_fps"],
                        "total_vehicles": p["total_vehicles"],
                        "class_counts": p["class_counts"],
                        "updated_at": time.time(),
                    })

            summary = pipeline.process_video(
                input_video_path=input_path,
                output_video_path=str(out_video_path),
                output_csv_path=str(out_csv_path),
                conf_threshold=req.conf_threshold,
                progress_callback=on_progress,
            )

            with state_lock:
                if session_id in sessions:
                    sessions[session_id].update({
                        "status": "completed",
                        "progress_percent": 100.0,
                        "total_vehicles": summary["total_vehicles"],
                        "class_counts": summary["class_counts"],
                        "mean_confidence": summary["mean_confidence"],
                        "duration_seconds": summary["duration_seconds"],
                        "current_fps": summary["fps"],
                        "tracked_vehicles": summary["tracked_vehicles"],
                        "updated_at": time.time(),
                    })
            logger.info("Completed %s - Total Vehicles: %s", session_id, summary["total_vehicles"])

        except Exception as exc:
            logger.exception("Detection failed for %s", session_id)
            safe_error = (
                "Could not process video stream. Please verify the file is a valid video."
                if isinstance(exc, RuntimeError)
                else "Video detection encountered an internal processing error."
            )
            with state_lock:
                if session_id in sessions:
                    sessions[session_id].update({
                        "status": "failed",
                        "error": safe_error,
                        "updated_at": time.time(),
                    })
        finally:
            with state_lock:
                pending_jobs_count = max(0, pending_jobs_count - 1)
                if bound_upload_id and bound_upload_id in active_upload_refs:
                    remaining = active_upload_refs[bound_upload_id] - 1
                    if remaining <= 0:
                        active_upload_refs.pop(bound_upload_id, None)
                    else:
                        active_upload_refs[bound_upload_id] = remaining

    try:
        processing_executor.submit(worker)
    except Exception:
        with state_lock:
            pending_jobs_count = max(0, pending_jobs_count - 1)
            if bound_upload_id and bound_upload_id in active_upload_refs:
                remaining = active_upload_refs[bound_upload_id] - 1
                if remaining <= 0:
                    active_upload_refs.pop(bound_upload_id, None)
                else:
                    active_upload_refs[bound_upload_id] = remaining
            sessions.pop(session_id, None)
        logger.exception("Failed to enqueue detection job %s", session_id)
        raise HTTPException(status_code=503, detail="Detection worker pool unavailable.")

    return {
        "success": True,
        "session_id": session_id,
        "session_token": session_token,
        "status": "processing",
        "message": f"Detection started on {source_name}",
    }


@app.get("/api/status/{session_id}")
def get_session_status(
    session_id: str,
    request: Request,
    token: Optional[str] = Query(default=None),
):
    return _authorize_session(session_id, request, token_query=token)


@app.get("/api/results/{session_id}")
def get_session_results(
    session_id: str,
    request: Request,
    token: Optional[str] = Query(default=None),
):
    session_data = _authorize_session(session_id, request, token_query=token)
    if session_data["status"] != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"Session is currently '{session_data['status']}'.",
        )
    return session_data


@app.get("/api/latest-result")
def get_latest_result(
    request: Request,
    session_id: Optional[str] = Query(default=None),
    token: Optional[str] = Query(default=None),
):
    """
    Private session-scoped lookup. Global unauthenticated cross-user session
    history is disabled to enforce session isolation.
    """
    if not session_id:
        raise HTTPException(
            status_code=401,
            detail="Private session_id and token are required to retrieve results.",
        )
    session_data = _authorize_session(session_id, request, token_query=token)
    if session_data["status"] != "completed":
        return {"available": False, "status": session_data["status"]}
    return session_data


@app.get("/api/stream/video/{session_id}")
def stream_video(
    session_id: str,
    request: Request,
    token: Optional[str] = Query(default=None),
):
    _authorize_session(session_id, request, token_query=token)
    video_file = ensure_within_directory(OUTPUTS_DIR / f"{session_id}_annotated.mp4", OUTPUTS_DIR)
    if not video_file.exists():
        raise HTTPException(
            status_code=404,
            detail="Processed video file not found or expired.",
        )
    return FileResponse(
        path=str(video_file),
        filename=f"AutoVision_{session_id}_annotated.mp4",
        media_type="video/mp4",
        content_disposition_type="inline",
    )


@app.get("/api/download/csv/{session_id}")
def download_csv(
    session_id: str,
    request: Request,
    token: Optional[str] = Query(default=None),
):
    _authorize_session(session_id, request, token_query=token)
    csv_file = ensure_within_directory(REPORTS_DIR / f"{session_id}_report.csv", REPORTS_DIR)
    if not csv_file.exists():
        raise HTTPException(
            status_code=404,
            detail="CSV report file not found or expired.",
        )
    return FileResponse(
        path=str(csv_file),
        filename=f"AutoVision_{session_id}_results.csv",
        media_type="text/csv",
    )


@app.get("/api/download/video/{session_id}")
def download_video(
    session_id: str,
    request: Request,
    token: Optional[str] = Query(default=None),
):
    _authorize_session(session_id, request, token_query=token)
    video_file = ensure_within_directory(OUTPUTS_DIR / f"{session_id}_annotated.mp4", OUTPUTS_DIR)
    if not video_file.exists():
        raise HTTPException(
            status_code=404,
            detail="Processed video file not found or expired.",
        )
    return FileResponse(
        path=str(video_file),
        filename=f"AutoVision_{session_id}_annotated.mp4",
        media_type="video/mp4",
    )


if __name__ == "__main__":
    import uvicorn

    logger.info("Starting AutoVision AI backend on %s:%s", HOST, PORT)
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=False)
