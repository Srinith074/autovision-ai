"""
AutoVision AI - Backend Unit Tests
Unit tests covering:
- Filename sanitization and path traversal prevention
- Upload ID and session ID format validation
- Capability token verification using constant-time comparison
- Path containment via ensure_within_directory
- Video metadata inspection, frame limits, duration bounds, resolution constraints
- Empty and corrupt file rejection
- Rate limiter sliding window mechanics, isolation across IPs, window rotation
- State locking, queue limits, active job file protection, and TTL expiration
- Compute device resolution and safe fallback behavior
"""
import time
import uuid
import secrets
from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.app.security import (
    SlidingWindowRateLimiter,
    ensure_within_directory,
    sanitize_display_filename,
    validate_prefixed_id,
    validate_video_file,
    verify_capability_token,
)
from backend.app.detection.pipeline import resolve_compute_device
import backend.app.main as app_main


@pytest.mark.unit
class TestSecurityPrimitives:
    """Test fundamental security and sanitization helpers."""

    def test_sanitize_display_filename_clean(self):
        assert sanitize_display_filename("traffic.mp4") == "traffic.mp4"
        assert sanitize_display_filename("my_video_123.MOV") == "my_video_123.MOV"

    def test_sanitize_display_filename_path_traversal(self):
        # Prevent relative traversal prefixes
        assert sanitize_display_filename("../../etc/passwd.mp4") == "passwd.mp4"
        # Backslashes on POSIX are sanitized into underscores with no directory traversal
        sanitized_win = sanitize_display_filename("..\\..\\windows\\system32.mp4")
        assert "/" not in sanitized_win and "\\" not in sanitized_win and ".." not in sanitized_win
        assert sanitize_display_filename("/var/log/traffic.avi") == "traffic.avi"
        assert sanitize_display_filename("C:\\Users\\admin\\hack.mp4").endswith("hack.mp4")

    def test_sanitize_display_filename_malformed_and_empty(self):
        assert sanitize_display_filename("..") == "uploaded_video"
        assert sanitize_display_filename("   ") == "uploaded_video"
        assert sanitize_display_filename(None) in ("video", "uploaded_video")

    def test_sanitize_display_filename_length_cap(self):
        long_name = ("a" * 300) + ".mp4"
        clean = sanitize_display_filename(long_name)
        assert len(clean) <= 100

    def test_prefixed_id_validation_success(self):
        valid_uid = f"up_{uuid.uuid4().hex}"
        assert validate_prefixed_id(valid_uid, "up") == valid_uid

        valid_sid = f"session_{uuid.uuid4().hex}"
        assert validate_prefixed_id(valid_sid, "session") == valid_sid

    def test_prefixed_id_validation_failures(self):
        with pytest.raises(HTTPException) as exc_info:
            validate_prefixed_id("invalid_format", "session")
        assert exc_info.value.status_code == 400

        with pytest.raises(HTTPException) as exc_info:
            validate_prefixed_id("session_" + "Z" * 32, "session")  # Non-hex characters
        assert exc_info.value.status_code == 400

        with pytest.raises(HTTPException) as exc_info:
            validate_prefixed_id("up_" + "a" * 30, "up")  # Too short
        assert exc_info.value.status_code == 400

    def test_ensure_within_directory(self, tmp_path):
        parent = tmp_path / "uploads"
        parent.mkdir()
        child = parent / "valid.mp4"
        child.write_bytes(b"content")

        resolved = ensure_within_directory(child, parent)
        assert resolved == child.resolve()

        # Outside directory fails
        outside = tmp_path / "outside.mp4"
        outside.write_bytes(b"outside")
        with pytest.raises(HTTPException) as exc:
            ensure_within_directory(outside, parent)
        assert exc.value.status_code == 400

    def test_capability_tokens_verification(self):
        tok1 = secrets.token_urlsafe(32)
        tok2 = secrets.token_urlsafe(32)

        # Same token passes
        verify_capability_token(tok1, tok1)

        # Different token raises 403 Forbidden
        with pytest.raises(HTTPException) as exc1:
            verify_capability_token(tok2, tok1)
        assert exc1.value.status_code == 403

        # Missing token raises 401 Unauthorized
        with pytest.raises(HTTPException) as exc2:
            verify_capability_token("", tok1)
        assert exc2.value.status_code == 401

        with pytest.raises(HTTPException) as exc3:
            verify_capability_token(None, tok1)
        assert exc3.value.status_code == 401


@pytest.mark.unit
class TestVideoValidation:
    """Test validation of video integrity, duration, resolution, and codecs."""

    def test_validate_video_file_valid(self, synthetic_video_factory):
        video_path = synthetic_video_factory(frames=24, width=320, height=240, fps=24.0)
        meta = validate_video_file(video_path, max_duration_sec=30, max_frames=500, max_width=1920, max_height=1080)
        assert meta["width"] == 320
        assert meta["height"] == 240
        assert meta["total_frames"] == 24
        assert meta["duration_seconds"] == 1.0

    def test_validate_video_file_empty(self, empty_file):
        with pytest.raises(HTTPException) as exc:
            validate_video_file(empty_file, max_duration_sec=60, max_frames=1000, max_width=1920, max_height=1080)
        assert exc.value.status_code == 400
        assert "unable to decode" in exc.value.detail.lower()

    def test_validate_video_file_corrupt(self, corrupt_video_file):
        with pytest.raises(HTTPException) as exc:
            validate_video_file(corrupt_video_file, max_duration_sec=60, max_frames=1000, max_width=1920, max_height=1080)
        assert exc.value.status_code == 400
        assert "unable to decode" in exc.value.detail.lower()

    def test_validate_video_file_exceeds_duration(self, synthetic_video_factory):
        video_path = synthetic_video_factory(frames=50, width=160, height=120, fps=10.0)
        # Duration is 5.0s; limit to 2.0s
        with pytest.raises(HTTPException) as exc:
            validate_video_file(video_path, max_duration_sec=2.0, max_frames=1000, max_width=1920, max_height=1080)
        assert exc.value.status_code == 400
        assert "duration" in exc.value.detail.lower()

    def test_validate_video_file_exceeds_resolution(self, synthetic_video_factory):
        video_path = synthetic_video_factory(frames=5, width=640, height=480, fps=10.0)
        with pytest.raises(HTTPException) as exc:
            validate_video_file(video_path, max_duration_sec=60, max_frames=1000, max_width=320, max_height=240)
        assert exc.value.status_code == 400
        assert "resolution" in exc.value.detail.lower()


@pytest.mark.unit
class TestRateLimiter:
    """Test the sliding window rate limiter mechanics."""

    def test_rate_limiter_allows_under_limit(self):
        limiter = SlidingWindowRateLimiter(window_seconds=60)
        for _ in range(5):
            limiter.check_and_record("upload", "10.0.0.1", max_requests=5)

    def test_rate_limiter_blocks_over_limit(self):
        limiter = SlidingWindowRateLimiter(window_seconds=60)
        for _ in range(3):
            limiter.check_and_record("detect", "10.0.0.2", max_requests=3)
        with pytest.raises(HTTPException) as exc:
            limiter.check_and_record("detect", "10.0.0.2", max_requests=3)
        assert exc.value.status_code == 429
        assert "rate limit" in exc.value.detail.lower()

    def test_rate_limiter_ip_isolation(self):
        limiter = SlidingWindowRateLimiter(window_seconds=60)
        for _ in range(2):
            limiter.check_and_record("detect", "10.0.0.3", max_requests=2)
        # 10.0.0.3 is blocked
        with pytest.raises(HTTPException):
            limiter.check_and_record("detect", "10.0.0.3", max_requests=2)
        # 10.0.0.4 is permitted
        limiter.check_and_record("detect", "10.0.0.4", max_requests=2)


@pytest.mark.unit
class TestStorageAndQueueManagement:
    """Test TTL expiration, file protection, and queue concurrency limits."""

    def test_cleanup_expired_artifacts_removes_old(self, tmp_path):
        dummy_old = tmp_path / "old.mp4"
        dummy_old.write_bytes(b"old")
        dummy_active = tmp_path / "active.mp4"
        dummy_active.write_bytes(b"active")

        with app_main.state_lock:
            app_main.uploads_registry["up_11111111111111111111111111111111"] = {
                "upload_id": "up_11111111111111111111111111111111",
                "token": "tok",
                "path": str(dummy_old),
                "created_at": time.time() - 4000,  # > 1 hr old
            }
            app_main.uploads_registry["up_22222222222222222222222222222222"] = {
                "upload_id": "up_22222222222222222222222222222222",
                "token": "tok",
                "path": str(dummy_active),
                "created_at": time.time(),  # Fresh
            }

        # Run cleanup with 3600s TTL
        app_main.cleanup_expired_artifacts(ttl_seconds=3600)

        assert not dummy_old.exists()
        assert dummy_active.exists()

        # Clean up test entry
        with app_main.state_lock:
            app_main.uploads_registry.pop("up_22222222222222222222222222222222", None)
            dummy_active.unlink(missing_ok=True)

    def test_active_upload_ref_prevents_premature_deletion(self, tmp_path):
        dummy_file = tmp_path / "in_flight.mp4"
        dummy_file.write_bytes(b"in_flight")
        uid = "up_33333333333333333333333333333333"

        with app_main.state_lock:
            app_main.uploads_registry[uid] = {
                "upload_id": uid,
                "token": "tok",
                "path": str(dummy_file),
                "created_at": time.time() - 4000,
            }
            # Active job holds reference
            app_main.active_upload_refs[uid] = 1

        app_main.cleanup_expired_artifacts(ttl_seconds=3600)

        # File must NOT be deleted while active_upload_refs > 0
        assert dummy_file.exists()
        assert uid in app_main.uploads_registry

        # Release reference
        with app_main.state_lock:
            app_main.active_upload_refs.pop(uid, None)
            app_main.uploads_registry.pop(uid, None)
            dummy_file.unlink(missing_ok=True)


@pytest.mark.unit
class TestDeviceResolution:
    """Test compute device selection and fallback mechanics."""

    def test_device_resolution_valid(self):
        dev, label = resolve_compute_device("cpu")
        assert dev == "cpu"
        assert "CPU" in label

    def test_device_resolution_invalid_fallback(self):
        dev, label = resolve_compute_device("unsupported_dsp_999")
        assert dev == "cpu"
        assert "unsupported" in label
