"""
AutoVision AI - Backend Security & Validation Helpers
Provides path-containment checks, upload media validation, capability token
verification, sliding-window rate limiting, and error sanitization.
"""
import math
import re
import secrets
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, Optional, Tuple

import cv2
from fastapi import HTTPException, Request

MIN_VIDEO_DIM = 16
MAX_TRACKED_RATE_KEYS = 4096
SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
UUID_HEX_RE = re.compile(r"^[0-9a-f]{32}$")


def sanitize_display_filename(filename: Optional[str]) -> str:
    """Return a safe display-only filename stripped of directory components."""
    base = Path(filename or "video").name.strip()
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        return "uploaded_video"
    return cleaned[:100]


def validate_prefixed_id(value: str, prefix: str) -> str:
    """Validate an internal identifier of the form `<prefix>_<32-hex-chars>`."""
    expected_prefix = f"{prefix}_"
    if not value or not value.startswith(expected_prefix):
        raise HTTPException(status_code=400, detail=f"Invalid {prefix} identifier format.")
    hex_part = value[len(expected_prefix):]
    if not UUID_HEX_RE.match(hex_part):
        raise HTTPException(status_code=400, detail=f"Invalid {prefix} identifier format.")
    return value


def ensure_within_directory(target: Path, parent: Path) -> Path:
    """Resolve `target` and verify it stays strictly inside `parent`."""
    resolved_parent = parent.resolve()
    resolved_target = target.resolve()
    if resolved_target == resolved_parent or not resolved_target.is_relative_to(resolved_parent):
        raise HTTPException(status_code=400, detail="Invalid resource path.")
    return resolved_target


def verify_capability_token(provided_token: Optional[str], expected_token: str) -> None:
    """Verify a per-upload or per-session capability token using constant-time comparison."""
    if not provided_token:
        raise HTTPException(status_code=401, detail="Authentication token required for this resource.")
    if not secrets.compare_digest(provided_token, expected_token):
        raise HTTPException(status_code=403, detail="Invalid or unauthorized access token.")


def extract_client_ip(request: Request, trust_proxy: bool = False) -> str:
    """Extract client IP address without blindly trusting spoofable headers."""
    if trust_proxy:
        forwarded_for = request.headers.get("x-forwarded-for", "").strip()
        if forwarded_for:
            # Use the first client address added at the edge proxy.
            first_ip = forwarded_for.split(",")[0].strip()
            if first_ip:
                return first_ip[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-IP sliding-window rate limiter."""

    def __init__(self, window_seconds: int = 60):
        self.window_seconds = max(1, window_seconds)
        self._lock = threading.Lock()
        self._hits: Dict[Tuple[str, str], Deque[float]] = {}

    def check_and_record(self, bucket: str, client_ip: str, max_requests: int) -> None:
        """Record a request or raise HTTP 429 if the per-IP limit is exceeded."""
        if max_requests <= 0:
            return
        now = time.monotonic()
        cutoff = now - self.window_seconds
        key = (bucket, client_ip)

        with self._lock:
            if len(self._hits) >= MAX_TRACKED_RATE_KEYS and key not in self._hits:
                self._prune_expired_locked(cutoff)
                if len(self._hits) >= MAX_TRACKED_RATE_KEYS:
                    # Evict the oldest bucket if map is still saturated.
                    oldest_key = next(iter(self._hits))
                    del self._hits[oldest_key]

            timestamps = self._hits.setdefault(key, deque())
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= max_requests:
                retry_after = max(1, int(math.ceil(self.window_seconds - (now - timestamps[0]))))
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please wait before retrying.",
                    headers={"Retry-After": str(retry_after)},
                )

            timestamps.append(now)

    def _prune_expired_locked(self, cutoff: float) -> None:
        stale_keys = [
            k for k, dq in self._hits.items()
            if not dq or dq[-1] <= cutoff
        ]
        for k in stale_keys:
            del self._hits[k]


def validate_video_file(
    video_path: Path,
    max_duration_sec: float,
    max_frames: int,
    max_width: int,
    max_height: int,
) -> Dict[str, Any]:
    """
    Validate that `video_path` is a readable, non-corrupt video within
    resolution, frame-count, and duration limits.
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        cap.release()
        raise HTTPException(
            status_code=400,
            detail="Invalid or unsupported video file. Unable to decode video container.",
        )

    try:
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        fps = raw_fps if (math.isfinite(raw_fps) and 1.0 <= raw_fps <= 240.0) else 24.0
        reported_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        if width < MIN_VIDEO_DIM or height < MIN_VIDEO_DIM:
            raise HTTPException(
                status_code=400,
                detail="Video dimensions are invalid or too small for detection.",
            )
        if width > max_width or height > max_height:
            raise HTTPException(
                status_code=400,
                detail=f"Video resolution ({width}x{height}) exceeds maximum allowed ({max_width}x{max_height}).",
            )

        # Decode the first frame to reject empty or corrupt containers immediately.
        ret, frame = cap.read()
        if not ret or frame is None or frame.size == 0:
            raise HTTPException(
                status_code=400,
                detail="Video contains no decodable frames or appears corrupted.",
            )

        if reported_frames > max_frames:
            raise HTTPException(
                status_code=400,
                detail=f"Video exceeds maximum allowed frame count ({max_frames} frames).",
            )

        estimated_duration = round(reported_frames / fps, 2) if reported_frames > 0 else 0.0
        if estimated_duration > max_duration_sec:
            raise HTTPException(
                status_code=400,
                detail=f"Video duration ({estimated_duration}s) exceeds maximum allowed ({int(max_duration_sec)}s).",
            )

        return {
            "width": width,
            "height": height,
            "fps": round(fps, 2),
            "total_frames": max(reported_frames, 1),
            "duration_seconds": estimated_duration,
        }
    finally:
        cap.release()
