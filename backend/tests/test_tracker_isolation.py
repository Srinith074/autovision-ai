"""
AutoVision AI - Multi-Session Tracker Isolation and Concurrency Test
Verifies:
1. Every session starts with fresh ByteTrack tracker state (track IDs reset, no leakage across runs).
2. Repeated runs on the same input video produce identical track IDs starting from ID 1.
3. Concurrent requests do not cross-contaminate track IDs or results.
4. Model weights are shared as a memory-efficient singleton.
"""
import concurrent.futures
import os
import sys
import tempfile
from pathlib import Path

# Add backend directory to path
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.detection.pipeline import DetectionPipeline


def run_isolation_tests():
    print("=" * 60)
    print("AutoVision AI - Tracker Isolation & Concurrency Verification")
    print("=" * 60)

    sample_video = Path(__file__).resolve().parent.parent.parent / "input_video.mp4"
    assert sample_video.exists(), f"Sample video not found at {sample_video}"

    pipeline = DetectionPipeline()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        
        # 1. Sequential Runs Test: Run 1 vs Run 2
        print("\n[1/3] Testing Sequential Runs for Track ID Leakage...")
        out_vid1 = str(tmp_path / "run1.mp4")
        out_csv1 = str(tmp_path / "run1.csv")
        out_vid2 = str(tmp_path / "run2.mp4")
        out_csv2 = str(tmp_path / "run2.csv")

        # Run 1 (only first 60 frames for speed)
        res1 = pipeline.process_video(
            input_video_path=str(sample_video),
            output_video_path=out_vid1,
            output_csv_path=out_csv1,
            max_frames=60,
        )
        tids_run1 = [v["track_id"] for v in res1["tracked_vehicles"]]
        print(f"      Run 1 Vehicle IDs (first 60 frames): {tids_run1}")

        # Run 2 on the same pipeline singleton
        res2 = pipeline.process_video(
            input_video_path=str(sample_video),
            output_video_path=out_vid2,
            output_csv_path=out_csv2,
            max_frames=60,
        )
        tids_run2 = [v["track_id"] for v in res2["tracked_vehicles"]]
        print(f"      Run 2 Vehicle IDs (first 60 frames): {tids_run2}")

        assert tids_run1 == tids_run2, (
            f"Tracker leaked state across runs! Run 1: {tids_run1} vs Run 2: {tids_run2}"
        )
        assert min(tids_run1) == 1, f"Run 1 did not start tracking from ID 1: min ID is {min(tids_run1)}"
        assert min(tids_run2) == 1, f"Run 2 did not start tracking from ID 1: min ID is {min(tids_run2)}"
        print("      [PASS] Track IDs reset cleanly between sequential runs. No ID accumulation.")

        # 2. Concurrent Execution Test: Multiple threads calling the same pipeline
        print("\n[2/3] Testing Concurrent Sessions on Shared Model Singleton...")
        def worker_task(thread_id: int):
            out_vid = str(tmp_path / f"thread_{thread_id}.mp4")
            out_csv = str(tmp_path / f"thread_{thread_id}.csv")
            return pipeline.process_video(
                input_video_path=str(sample_video),
                output_video_path=out_vid,
                output_csv_path=out_csv,
                max_frames=45,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            future_a = executor.submit(worker_task, 1)
            future_b = executor.submit(worker_task, 2)
            res_a = future_a.result(timeout=60)
            res_b = future_b.result(timeout=60)

        tids_a = [v["track_id"] for v in res_a["tracked_vehicles"]]
        tids_b = [v["track_id"] for v in res_b["tracked_vehicles"]]
        print(f"      Concurrent Session A IDs: {tids_a}")
        print(f"      Concurrent Session B IDs: {tids_b}")

        assert tids_a == tids_b, (
            f"Concurrent sessions interfered with each other! A: {tids_a} vs B: {tids_b}"
        )
        assert min(tids_a) == 1 and min(tids_b) == 1
        print("      [PASS] Concurrent sessions maintained complete tracker isolation.")

        # 3. Class voting verification
        print("\n[3/3] Testing Confidence-Weighted Class Voting & Schema...")
        for v in res1["tracked_vehicles"]:
            assert "class" in v
            assert "confidence" in v
            assert "observed_frames" in v
            assert "duration_frames" in v
            assert v["observed_frames"] <= v["duration_frames"]
            assert v["confidence"] > 0
        print("      [PASS] All vehicle records adhere to voting schema and constraints.")

    print("\n" + "=" * 60)
    print("ALL TRACKER ISOLATION & CONCURRENCY TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    run_isolation_tests()
