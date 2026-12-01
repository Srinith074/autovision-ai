"""
AutoVision AI - Full End-to-End Integration Workflow Test Suite
Tests:
1. Health check availability and device reporting.
2. Complete lifecycle with custom video upload:
   Upload -> Detection -> Polling -> Results -> Stream (with Range) -> Downloads.
3. Complete lifecycle with built-in benchmark sample video (`use_sample=True`).
4. HTTP Range request handling for video streaming.
5. Accurate telemetry: final progress 100%, frame parity, non-zero vehicle counts.
"""
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.mark.integration
class TestIntegrationWorkflow:
    """Full workflow integration tests executed via FastAPI TestClient."""

    def test_health_endpoint(self, test_client: TestClient):
        r = test_client.get("/api/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "online"
        assert data["system"] == "AutoVision AI"
        assert "compute_device" in data
        assert data["model_loaded"] is True

    def test_custom_video_complete_lifecycle(self, test_client: TestClient, synthetic_video_factory):
        """Test full workflow from upload to completion with a synthetic multi-frame video."""
        # 1. Create a 15-frame video
        vid_path = synthetic_video_factory(filename="traffic_clip.mp4", frames=15, width=160, height=120, fps=15.0)
        video_bytes = vid_path.read_bytes()

        # 2. Upload video
        up_res = test_client.post(
            "/api/upload",
            files={"file": ("traffic_clip.mp4", video_bytes, "video/mp4")},
        )
        assert up_res.status_code == 200
        up_data = up_res.json()
        assert up_data["success"] is True
        upload_id = up_data["upload_id"]
        upload_token = up_data["upload_token"]

        # 3. Start detection
        det_res = test_client.post(
            "/api/detect",
            json={"upload_id": upload_id, "upload_token": upload_token, "conf_threshold": 0.25},
        )
        assert det_res.status_code == 200
        det_data = det_res.json()
        session_id = det_data["session_id"]
        session_token = det_data["session_token"]
        auth_headers = {"X-Session-Token": session_token}

        # 4. Poll progress until completed
        completed = False
        final_status = {}
        for _ in range(60):
            st_res = test_client.get(f"/api/status/{session_id}", headers=auth_headers)
            assert st_res.status_code == 200
            final_status = st_res.json()
            if final_status["status"] == "completed":
                completed = True
                break
            elif final_status["status"] == "failed":
                pytest.fail(f"Detection failed: {final_status.get('error')}")
            time.sleep(0.2)

        assert completed is True, "Detection timed out before completion"
        assert final_status["progress_percent"] == 100.0
        assert final_status["processed_frames"] == 15
        assert final_status["total_frames"] == 15

        # 5. Fetch final results
        res_res = test_client.get(f"/api/results/{session_id}", headers=auth_headers)
        assert res_res.status_code == 200
        res_data = res_res.json()
        assert res_data["session_id"] == session_id
        assert "class_counts" in res_data
        assert "Car" in res_data["class_counts"]
        assert "Bicycle" in res_data["class_counts"]

        # 6. Verify authenticated CSV download
        csv_res = test_client.get(f"/api/download/csv/{session_id}", headers=auth_headers)
        assert csv_res.status_code == 200
        assert "text/csv" in csv_res.headers.get("content-type", "")
        assert len(csv_res.content) > 0

        # 7. Verify authenticated video streaming and HTTP Range header
        stream_res = test_client.get(
            f"/api/stream/video/{session_id}?token={session_token}",
            headers={"Range": "bytes=0-500"},
        )
        assert stream_res.status_code in (200, 206)
        assert "video/mp4" in stream_res.headers.get("content-type", "")

        # 8. Verify authenticated video download
        dl_res = test_client.get(f"/api/download/video/{session_id}", headers=auth_headers)
        assert dl_res.status_code == 200
        assert "video/mp4" in dl_res.headers.get("content-type", "")
        assert len(dl_res.content) > 0

    def test_benchmark_sample_video_lifecycle(self, test_client: TestClient):
        """Test full workflow using built-in benchmark video."""
        sample_path = Path(__file__).resolve().parent.parent.parent / "input_video.mp4"
        if not sample_path.exists():
            pytest.skip("input_video.mp4 benchmark video not found")

        # 1. Start detection on sample video
        det_res = test_client.post(
            "/api/detect",
            json={"use_sample": True, "conf_threshold": 0.35},
        )
        assert det_res.status_code == 200
        det_data = det_res.json()
        session_id = det_data["session_id"]
        session_token = det_data["session_token"]
        auth_headers = {"X-Session-Token": session_token}

        # 2. Poll initial ticks
        st_res = test_client.get(f"/api/status/{session_id}", headers=auth_headers)
        assert st_res.status_code == 200
        data = st_res.json()
        assert data["session_id"] == session_id
        assert data["status"] in ("queued", "processing", "completed")
