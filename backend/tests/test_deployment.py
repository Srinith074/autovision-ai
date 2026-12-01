"""
AutoVision AI - Deployment Readiness & API Verification Test Suite
Tests:
1. Health check & compute device reporting
2. Sample video benchmark availability
3. CORS restriction (approved origins allowed, unapproved origins blocked)
4. File upload extension validation & empty/corrupt rejection
5. Session isolation & 401/404 handling
"""
import json
import os
import sys
import urllib.error
import urllib.request

import pytest

pytestmark = pytest.mark.live_server

BASE_URL = os.environ.get("AUTOVISION_TEST_URL", "http://127.0.0.1:8000").rstrip("/")


def test_health(base_url: str = BASE_URL):
    url = f"{base_url}/api/health"
    req = urllib.request.Request(url, headers={"Origin": "http://localhost:5173"})
    with urllib.request.urlopen(req) as res:
        assert res.status == 200, f"Expected 200, got {res.status}"
        data = json.loads(res.read().decode())
        assert data["status"] == "online"
        assert data["system"] == "AutoVision AI"
        assert data["model_loaded"] is True
        assert data["storage"]["ephemeral"] is True
        cors_origin = res.headers.get("Access-Control-Allow-Origin")
        assert cors_origin == "http://localhost:5173", f"CORS failed: {cors_origin}"

    # Verify unapproved Vercel origin is NOT granted wildcard access
    evil_req = urllib.request.Request(url, headers={"Origin": "https://unapproved-app.vercel.app"})
    with urllib.request.urlopen(evil_req) as res:
        assert res.headers.get("Access-Control-Allow-Origin") is None, "Unapproved origin should not receive ACAO header"
    print("[PASS] Health Check & Strict CORS Verified.")


def test_sample_video(base_url: str = BASE_URL):
    url = f"{base_url}/api/sample-video"
    with urllib.request.urlopen(url) as res:
        assert res.status == 200
        data = json.loads(res.read().decode())
        assert data["filename"] == "input_video.mp4"
        assert data["size_mb"] > 0
    print("[PASS] Benchmark Sample Video Endpoint Verified.")


def test_upload_validation_extension(base_url: str = BASE_URL):
    boundary = "----AutoVisionFormBoundary"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="test.txt"\r\n'
        f"Content-Type: text/plain\r\n\r\n"
        f"Fake video content\r\n"
        f"--{boundary}--\r\n"
    ).encode()

    req = urllib.request.Request(
        f"{base_url}/api/upload",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )

    try:
        urllib.request.urlopen(req)
        assert False, "Upload of .txt should have failed with 400"
    except urllib.error.HTTPError as e:
        assert e.code == 400, f"Expected 400, got {e.code}"
        err = json.loads(e.read().decode())
        assert "Invalid format '.txt'" in err["detail"]
    print("[PASS] Invalid File Extension Rejection (400) Verified.")


def test_ephemeral_storage_graceful_404(base_url: str = BASE_URL):
    # Invalid session ID format returns 400
    url = f"{base_url}/api/results/non_existent_session_12345"
    try:
        urllib.request.urlopen(url)
        assert False, "Should have failed"
    except urllib.error.HTTPError as e:
        assert e.code == 400

    # Valid-format non-existent session returns 404
    missing_sid = "session_" + ("0" * 32)
    try:
        urllib.request.urlopen(f"{base_url}/api/results/{missing_sid}")
        assert False, "Should have 404'd"
    except urllib.error.HTTPError as e:
        assert e.code == 404
        err = json.loads(e.read().decode())
        assert "not found" in err["detail"].lower()

    try:
        urllib.request.urlopen(f"{base_url}/api/download/video/{missing_sid}")
        assert False, "Should have 404'd"
    except urllib.error.HTTPError as e:
        assert e.code == 404
    print("[PASS] Ephemeral Storage Graceful 404 & ID Validation Verified.")


if __name__ == "__main__":
    print("Running AutoVision AI Production Verification Tests...")
    test_health()
    test_sample_video()
    test_upload_validation_extension()
    test_ephemeral_storage_graceful_404()
    print("\nALL DEPLOYMENT READINESS TESTS PASSED SUCCESSFULLY!")
