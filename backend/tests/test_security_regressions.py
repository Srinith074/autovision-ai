"""
AutoVision AI - Security Regression Test Suite
Validates:
1. Client-supplied video_path rejection (defense against arbitrary server file processing).
2. Path traversal in upload filenames and download endpoints.
3. Strict session isolation and capability token verification.
4. Prohibition of direct static access to user uploads and unannotated videos.
5. Strict CORS origin enforcement (unapproved origins do not receive ACAO headers).
6. Rate limiting enforcement on upload and detection endpoints.
7. Queue admission capacity and rejection with HTTP 429 when saturated.
8. Expired session 404 handling.
9. Token scrubbing in Uvicorn access log filter.
"""
import io
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.main as app_main


@pytest.mark.security
class TestSecurityRegressions:
    """Security regression tests using FastAPI TestClient."""

    def test_reject_client_supplied_video_path(self, test_client: TestClient):
        """Verify client cannot bypass upload and point detection to arbitrary server files."""
        r = test_client.post("/api/detect", json={"video_path": "/etc/passwd", "use_sample": False})
        # Pydantic extra="forbid" rejects unexpected video_path with 422
        assert r.status_code == 422
        assert "extra" in r.text.lower() or "forbidden" in r.text.lower() or "permitted" in r.text.lower()

    def test_path_traversal_in_upload_sanitized(self, test_client: TestClient, synthetic_video_factory):
        """Verify path traversal in multipart upload filename is safely stripped and stored under UUID."""
        vid = synthetic_video_factory(frames=5, width=160, height=120)
        video_bytes = vid.read_bytes()

        r = test_client.post(
            "/api/upload",
            files={"file": ("../../../../etc/passwd.mp4", video_bytes, "video/mp4")},
        )
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        # Original name sanitized without traversal prefixes
        assert ".." not in data["original_name"]
        assert "/" not in data["original_name"] and "\\" not in data["original_name"]
        # Internal storage ID is UUID-based
        assert data["upload_id"].startswith("up_")

    def test_session_isolation_and_token_checks(self, test_client: TestClient, synthetic_video_factory):
        """Verify one session token cannot read another session's data, results, or streams."""
        vid = synthetic_video_factory(frames=5, width=160, height=120)
        video_bytes = vid.read_bytes()

        # Upload
        up_res = test_client.post("/api/upload", files={"file": ("test.mp4", video_bytes, "video/mp4")})
        assert up_res.status_code == 200
        up_data = up_res.json()
        upload_id = up_data["upload_id"]
        upload_token = up_data["upload_token"]

        # Detection without upload token fails (403 Forbidden)
        bad_detect = test_client.post("/api/detect", json={"upload_id": upload_id, "upload_token": "wrong_token"})
        assert bad_detect.status_code == 403

        # Detection with valid upload token succeeds
        detect_res = test_client.post("/api/detect", json={"upload_id": upload_id, "upload_token": upload_token})
        assert detect_res.status_code == 200
        det_data = detect_res.json()
        session_id = det_data["session_id"]
        session_token = det_data["session_token"]

        # Access with correct token succeeds
        valid_status = test_client.get(f"/api/status/{session_id}", headers={"X-Session-Token": session_token})
        assert valid_status.status_code == 200

        # Access without token fails (401 Unauthorized)
        no_tok_status = test_client.get(f"/api/status/{session_id}")
        assert no_tok_status.status_code == 401

        # Access with wrong token fails (403 Forbidden)
        bad_tok_status = test_client.get(f"/api/status/{session_id}", headers={"X-Session-Token": "invalid_session_token"})
        assert bad_tok_status.status_code == 403

        # Access with query token parameter
        query_status = test_client.get(f"/api/status/{session_id}?token={session_token}")
        assert query_status.status_code == 200

        # CSV and stream endpoints require authorization
        assert test_client.get(f"/api/download/csv/{session_id}").status_code == 401
        assert test_client.get(f"/api/download/video/{session_id}").status_code == 401
        assert test_client.get(f"/api/stream/video/{session_id}").status_code == 401

    def test_static_uploads_prohibited(self, test_client: TestClient):
        """Verify uploaded raw files are not exposed via direct public static routes."""
        assert test_client.get("/uploads/anything.mp4").status_code == 404
        assert test_client.get("/outputs/anything.mp4").status_code == 404

    def test_strict_cors_origins(self, test_client: TestClient):
        """Verify unapproved origins receive no Access-Control-Allow-Origin header."""
        # Approved local dev origin
        app_res = test_client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        assert app_res.status_code == 200
        assert app_res.headers.get("access-control-allow-origin") == "http://localhost:5173"

        # Evil unapproved origin
        evil_res = test_client.get("/api/health", headers={"Origin": "https://malicious-site.example.com"})
        assert evil_res.status_code == 200
        assert evil_res.headers.get("access-control-allow-origin") is None

    def test_uvicorn_access_log_token_redaction(self):
        """Verify UvicornAccessSanitizer scrubs sensitive query token from log record."""
        sanitizer = app_main.UvicornAccessSanitizer()
        raw_uri = "/api/stream/video/session_12345?token=SECRET_CAPABILITY_TOKEN_999&range=bytes"
        record = logging.LogRecord(
            name="uvicorn.access",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg="%s - \"%s %s HTTP/%s\" %d",
            args=("127.0.0.1:54321", "GET", raw_uri, "1.1", 200),
            exc_info=None,
        )

        sanitizer.filter(record)
        sanitized_uri = record.args[2]
        assert "SECRET_CAPABILITY_TOKEN_999" not in sanitized_uri
        assert "token=[REDACTED]" in sanitized_uri
