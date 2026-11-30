"""
AutoVision AI - Phase 2 Backend Security Verification Tests
Uses FastAPI TestClient against the local application (zero remote calls).
"""
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import backend.app.main as app_main

client = TestClient(app_main.app)


def _make_mp4_bytes(tmp_path: Path, frames: int = 5, width: int = 160, height: int = 120, fps: float = 24.0) -> bytes:
    out = tmp_path / "sample.mp4"
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    assert writer.isOpened()
    for i in range(frames):
        frame = np.full((height, width, 3), (i * 20 % 255, 80, 120), dtype=np.uint8)
        writer.write(frame)
    writer.release()
    return out.read_bytes()


def run_security_suite(tmp_dir: Path) -> None:
    # 1. Reject client-supplied video_path
    r = client.post("/api/detect", json={"video_path": "backend/app/main.py", "use_sample": False})
    assert r.status_code == 422, f"Expected 422 for extra video_path, got {r.status_code}: {r.text}"

    # 2. Path traversal in upload filename is sanitized & never leaks server paths; corrupt/empty rejected
    r_empty = client.post(
        "/api/upload",
        files={"file": ("../../evil_empty.mp4", b"", "video/mp4")},
    )
    assert r_empty.status_code == 400, f"Expected 400 for empty upload, got {r_empty.status_code}"
    assert "/Users/" not in r_empty.text and "\\Users\\" not in r_empty.text

    r_corrupt = client.post(
        "/api/upload",
        files={"file": ("../../corrupt.mp4", b"\x00\x00\x00\x18ftypmp42notvalid", "video/mp4")},
    )
    assert r_corrupt.status_code == 400, f"Expected 400 for corrupt upload, got {r_corrupt.status_code}"
    assert "/Users/" not in r_corrupt.text

    # 3. Resolution validation
    oversized_bytes = _make_mp4_bytes(tmp_dir, frames=2, width=app_main.MAX_VIDEO_WIDTH + 64, height=120)
    r_res = client.post(
        "/api/upload",
        files={"file": ("huge_res.mp4", oversized_bytes, "video/mp4")},
    )
    assert r_res.status_code == 400, f"Expected 400 for oversized resolution, got {r_res.status_code}"

    # 4. Valid upload returns upload_id & upload_token (no video_path)
    valid_bytes = _make_mp4_bytes(tmp_dir, frames=8, width=320, height=240)
    r_up = client.post(
        "/api/upload",
        files={"file": ("../../sub/my traffic clip!.mp4", valid_bytes, "video/mp4")},
    )
    assert r_up.status_code == 200, f"Upload failed: {r_up.text}"
    up_data = r_up.json()
    assert "video_path" not in up_data
    assert up_data["upload_id"].startswith("up_")
    assert len(up_data["upload_token"]) >= 20
    assert "/" not in up_data["original_name"] and "\\" not in up_data["original_name"]

    # 5. Unauthorized / wrong upload_token rejected
    r_bad_tok = client.post(
        "/api/detect",
        json={"upload_id": up_data["upload_id"], "upload_token": "wrong-token", "use_sample": False},
    )
    assert r_bad_tok.status_code == 403

    # 6. Start detection with valid upload_id + upload_token
    r_det = client.post(
        "/api/detect",
        json={"upload_id": up_data["upload_id"], "upload_token": up_data["upload_token"], "use_sample": False},
    )
    assert r_det.status_code == 200, r_det.text
    det_data = r_det.json()
    sid = det_data["session_id"]
    stoken = det_data["session_token"]

    # Wait for completion
    for _ in range(40):
        st = client.get(f"/api/status/{sid}", headers={"X-Session-Token": stoken})
        assert st.status_code == 200
        if st.json()["status"] in ("completed", "failed"):
            break
        time.sleep(0.2)
    assert st.json()["status"] == "completed", st.json()

    # 7. Private session isolation checks
    assert client.get(f"/api/status/{sid}").status_code == 401
    assert client.get(f"/api/status/{sid}", headers={"X-Session-Token": "wrong"}).status_code == 403
    assert client.get(f"/api/results/{sid}").status_code == 401
    assert client.get(f"/api/download/csv/{sid}").status_code == 401
    assert client.get(f"/api/download/video/{sid}").status_code == 401
    assert client.get(f"/api/stream/video/{sid}").status_code == 401
    assert client.get("/api/latest-result").status_code == 401
    assert client.get(f"/outputs/videos/{sid}_annotated.mp4").status_code == 404
    assert client.get("/uploads/anything.mp4").status_code == 404

    # Path traversal in session_id blocked with 400
    assert client.get("/api/download/csv/..%2F..%2Fetc%2Fpasswd").status_code in (400, 404)

    # Authorized stream & downloads succeed
    r_stream = client.get(f"/api/stream/video/{sid}?token={stoken}")
    assert r_stream.status_code == 200
    assert "inline" in r_stream.headers.get("content-disposition", "")
    r_csv = client.get(f"/api/download/csv/{sid}", headers={"X-Session-Token": stoken})
    assert r_csv.status_code == 200

    # 8. CORS restriction
    r_good_cors = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert r_good_cors.headers.get("access-control-allow-origin") == "http://localhost:5173"
    r_bad_cors = client.get("/api/health", headers={"Origin": "https://attacker.vercel.app"})
    assert r_bad_cors.headers.get("access-control-allow-origin") is None

    # 9. Bounded concurrency queue cap (MAX_CONCURRENT_JOBS + MAX_QUEUED_JOBS)
    orig_pending = app_main.pending_jobs_count
    try:
        with app_main.state_lock:
            app_main.pending_jobs_count = app_main.MAX_CONCURRENT_JOBS + app_main.MAX_QUEUED_JOBS
        r_full = client.post("/api/detect", json={"use_sample": True})
        assert r_full.status_code == 429, f"Expected 429 when queue full, got {r_full.status_code}"
        assert "retry-after" in r_full.headers
    finally:
        with app_main.state_lock:
            app_main.pending_jobs_count = orig_pending

    # 10. Rate limiter enforcement
    original_limit = app_main.RATE_LIMIT_UPLOAD_PER_MIN
    try:
        app_main.RATE_LIMIT_UPLOAD_PER_MIN = 2
        app_main.rate_limiter._hits.clear()
        for _ in range(2):
            client.post("/api/upload", files={"file": ("x.txt", b"bad", "text/plain")})
        r_429 = client.post("/api/upload", files={"file": ("x.txt", b"bad", "text/plain")})
        assert r_429.status_code == 429
        assert "retry-after" in r_429.headers
    finally:
        app_main.RATE_LIMIT_UPLOAD_PER_MIN = original_limit
        app_main.rate_limiter._hits.clear()

    # 11. Automatic TTL cleanup
    cleaned = app_main.cleanup_expired_artifacts(ttl_seconds=-1)
    assert cleaned["removed_uploads"] >= 1
    assert cleaned["removed_sessions"] >= 1
    assert client.get(f"/api/status/{sid}", headers={"X-Session-Token": stoken}).status_code == 404

    print("ALL PHASE 2 SECURITY TESTS PASSED!")


if __name__ == "__main__":
    import tempfile
    import shutil

    td = Path(tempfile.mkdtemp(prefix="sec_test_"))
    try:
        run_security_suite(td)
    finally:
        shutil.rmtree(td, ignore_errors=True)
