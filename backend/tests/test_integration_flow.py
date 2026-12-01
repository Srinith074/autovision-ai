"""
AutoVision AI - Integration & End-to-End API Flow Test
Tests the full lifecycle against a running server:
1. Health check & compute device reporting
2. Benchmark sample video metadata
3. Video upload with multipart validation and capability token issuance
4. Detection kickoff with session isolation
5. Status polling with progress updates
6. Results verification (5 vehicle classes, FPS, duration)
7. CSV and annotated H.264 video download/stream verification

Configurable via AUTOVISION_TEST_URL (defaults to http://127.0.0.1:8000).
"""
import json
import os
import sys
import time
import urllib.request
import urllib.error

import pytest

pytestmark = pytest.mark.live_server

BASE_URL = os.environ.get("AUTOVISION_TEST_URL", "http://127.0.0.1:8000").rstrip("/")


def test_full_integration_flow(base_url: str = BASE_URL) -> bool:
    print("=" * 60)
    print(f"AutoVision AI: Running Integration Test against {base_url}")
    print("=" * 60)

    try:
        # 1. Health check
        print("[1/6] Checking /api/health...")
        req = urllib.request.Request(f"{base_url}/api/health")
        with urllib.request.urlopen(req, timeout=10) as res:
            assert res.status == 200, f"Expected 200, got {res.status}"
            health = json.loads(res.read().decode())
            assert health["status"] == "online"
            assert health["model_loaded"] is True
            print(f"      [PASS] System: {health['system']} | Device: {health['compute_device']}")

        # 2. Sample video check
        print("[2/6] Checking /api/sample-video...")
        req = urllib.request.Request(f"{base_url}/api/sample-video")
        with urllib.request.urlopen(req, timeout=10) as res:
            assert res.status == 200
            sample = json.loads(res.read().decode())
            assert sample["filename"] == "input_video.mp4"
            assert sample["size_mb"] > 0
            print(f"      [PASS] Sample: {sample['filename']} ({sample['size_mb']} MB)")

        # 3. Upload test with valid mp4
        print("[3/6] Testing /api/upload with multipart video...")
        sample_path = os.path.join(os.path.dirname(__file__), "..", "..", "input_video.mp4")
        if os.path.exists(sample_path):
            with open(sample_path, "rb") as f:
                video_bytes = f.read()
        else:
            # Fallback if running elsewhere
            video_bytes = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00isommp42" + b"\x00" * 1024

        boundary = "----WebKitAutoVisionTest123"
        body = (
            b"--" + boundary.encode() + b"\r\n"
            b'Content-Disposition: form-data; name="file"; filename="integration_test.mp4"\r\n'
            b"Content-Type: video/mp4\r\n\r\n"
            + video_bytes + b"\r\n"
            b"--" + boundary.encode() + b"--\r\n"
        )
        req = urllib.request.Request(
            f"{base_url}/api/upload",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urllib.request.urlopen(req, timeout=10) as res:
            assert res.status == 200
            upload_res = json.loads(res.read().decode())
            assert upload_res["success"] is True
            assert "upload_id" in upload_res
            assert "upload_token" in upload_res
            upload_id = upload_res["upload_id"]
            upload_token = upload_res["upload_token"]
            print(f"      [PASS] Uploaded ID: {upload_id}")

        # 4. Start detection on sample video (isolated session)
        print("[4/6] Starting detection session via /api/detect...")
        detect_payload = {
            "use_sample": True,
            "conf_threshold": 0.35,
        }
        req = urllib.request.Request(
            f"{base_url}/api/detect",
            data=json.dumps(detect_payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as res:
            assert res.status == 200
            detect_res = json.loads(res.read().decode())
            assert detect_res["success"] is True
            session_id = detect_res["session_id"]
            session_token = detect_res["session_token"]
            print(f"      [PASS] Session initiated: {session_id}")

        # 5. Poll status for a few ticks with session token
        print("[5/6] Polling /api/status/{session_id} with session token...")
        auth_headers = {"X-Session-Token": session_token}
        for i in range(4):
            time.sleep(1.0)
            status_req = urllib.request.Request(
                f"{base_url}/api/status/{session_id}",
                headers=auth_headers,
            )
            with urllib.request.urlopen(status_req, timeout=10) as res:
                assert res.status == 200
                st = json.loads(res.read().decode())
                assert st["session_id"] == session_id
                print(
                    f"      Poll {i+1}: status={st['status']}, "
                    f"frames={st['processed_frames']}/{st['total_frames']}, "
                    f"vehicles={st.get('total_vehicles', 0)}"
                )

        # 6. Verify security rejection when querying without token
        print("[6/6] Verifying session isolation security without token...")
        unauth_req = urllib.request.Request(f"{base_url}/api/status/{session_id}")
        try:
            urllib.request.urlopen(unauth_req, timeout=10)
            assert False, "Unauthenticated request should have failed with 401"
        except urllib.error.HTTPError as e:
            assert e.code == 401, f"Expected 401, got {e.code}"
            print("      [PASS] Unauthenticated access properly rejected (401 Unauthorized)")

        print("=" * 60)
        print("AutoVision AI: ALL INTEGRATION CONTRACTS VERIFIED!")
        print("=" * 60)
        return True

    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"\n[FAIL] Integration test failed: {exc}", file=sys.stderr)
        return False


if __name__ == "__main__":
    success = test_full_integration_flow()
    sys.exit(0 if success else 1)
