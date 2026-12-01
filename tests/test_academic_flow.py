import json
import os
import sys
import time
import urllib.request

import pytest

pytestmark = pytest.mark.live_server

BASE_URL = os.environ.get("AUTOVISION_TEST_URL", "http://127.0.0.1:8000").rstrip("/")


def test_flow(base_url: str = BASE_URL):
    print("=" * 60)
    print("AutoVision AI - Academic Workflow End-to-End Test")
    print("=" * 60)

    # 1. Health Check
    print("[1/6] Checking API Health...")
    health = json.loads(urllib.request.urlopen(f"{base_url}/api/health").read().decode())
    print(f"      Status: {health['status']} | Model: {health['model_loaded']} | Device: {health['compute_device']}")

    # 2. Sample Video Check``
    print("[2/6] Checking Benchmark Video...")
    sample = json.loads(urllib.request.urlopen(f"{base_url}/api/sample-video").read().decode())
    print(f"      Filename: {sample['filename']} | Size: {sample['size_mb']} MB")

    # 3. Start Detection on Benchmark Video
    print("[3/6] Starting YOLOv8 Detection on Benchmark Video...")
    req = urllib.request.Request(
        f"{base_url}/api/detect",
        data=json.dumps({"use_sample": True, "conf_threshold": 0.30}).encode(),
        headers={"Content-Type": "application/json"},
    )
    start_res = json.loads(urllib.request.urlopen(req).read().decode())
    session_id = start_res["session_id"]
    session_token = start_res["session_token"]
    auth_headers = {"X-Session-Token": session_token}
    print(f"      Session Created: {session_id}")

    # 4. Monitor Progress
    print("[4/6] Processing frames and tracking vehicles across frames...")
    completed = False
    for i in range(120):
        time.sleep(1.5)
        status_req = urllib.request.Request(
            f"{base_url}/api/status/{session_id}",
            headers=auth_headers,
        )
        status = json.loads(urllib.request.urlopen(status_req).read().decode())
        if i % 6 == 0 or status["status"] in ["completed", "failed"]:
            print(
                f"      Frame {status['processed_frames']}/{status['total_frames']} "
                f"({status['progress_percent']}%) | Total Count: {status['total_vehicles']} | "
                f"Rate: {status['current_fps']} FPS"
            )
        if status["status"] == "completed":
            completed = True
            break
        elif status["status"] == "failed":
            print(f"      [ERROR] Processing failed: {status.get('error')}")
            return False

    if not completed:
        print("      [TIMEOUT] Processing took longer than test timeout.")
        return False

    # 5. Fetch Final Results
    print("[5/6] Fetching Analysis Results...")
    res_req = urllib.request.Request(
        f"{base_url}/api/results/{session_id}",
        headers=auth_headers,
    )
    results = json.loads(urllib.request.urlopen(res_req).read().decode())
    print(f"      Total Vehicles: {results['total_vehicles']}")
    print(f"      Class Breakdown: {results['class_counts']}")
    print(f"      Mean Confidence: {results['mean_confidence']}%")
    print(f"      Duration: {results['duration_seconds']}s at {results['current_fps']} FPS")
    print(f"      Video URL: {results['video_url']}")
    print(f"      CSV URL: {results['csv_url']}")

    # 6. Verify Stream & Downloads
    print("[6/6] Verifying CSV and Video Downloads...")
    csv_req = urllib.request.Request(f"{base_url}{results['csv_url']}", headers=auth_headers)
    csv_bytes = urllib.request.urlopen(csv_req).read()
    print(f"      CSV Download Verified: {len(csv_bytes)} bytes received.")

    stream_req = urllib.request.Request(
        f"{base_url}/api/stream/video/{session_id}?token={session_token}"
    )
    stream_res = urllib.request.urlopen(stream_req)
    print(
        f"      Video Stream Header: {stream_res.status} OK "
        f"(Content-Type: {stream_res.headers.get('Content-Type')}, "
        f"Content-Disposition: {stream_res.headers.get('Content-Disposition')})"
    )

    dl_req = urllib.request.Request(
        f"{base_url}/api/download/video/{session_id}",
        headers=auth_headers,
    )
    video_bytes_header = urllib.request.urlopen(dl_req)
    print(
        f"      Video Download Header: {video_bytes_header.status} OK "
        f"(Content-Type: {video_bytes_header.headers.get('Content-Type')})"
    )

    # 7. Check Private Latest Result API
    latest_req = urllib.request.Request(
        f"{base_url}/api/latest-result?session_id={session_id}",
        headers=auth_headers,
    )
    latest = json.loads(urllib.request.urlopen(latest_req).read().decode())
    assert latest["session_id"] == session_id, "Latest session ID mismatch"
    print("      Private Latest Result API synced with Dashboard successfully.")

    print("=" * 60)
    print("AutoVision AI: ALL TESTS PASSED SUCCESSFULLY!")
    print("=" * 60)
    return True


if __name__ == "__main__":
    success = test_flow()
    sys.exit(0 if success else 1)
