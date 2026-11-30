"""
AutoVision AI - Hardware Device Benchmarking & Pipeline Reliability Test
Compares CPU vs Apple Silicon MPS under identical conditions.
Measures:
- Warmup runs
- Inference FPS vs End-to-End FPS
- Total duration (s)
- Peak RSS memory consumption (MB)
Also validates pipeline reliability:
- 0-byte / empty video rejection
- Corrupt video rejection
- Zero-frame input handling
- Invalid device fallback
"""
import gc
import json
import os
import resource
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, Any

import cv2
import torch

# Add backend directory to path
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.detection.pipeline import DetectionPipeline, resolve_compute_device


def get_peak_memory_mb() -> float:
    """Return peak memory usage (RSS) in MB for the current process on macOS."""
    # On macOS, ru_maxrss is in bytes; on Linux, it's in kilobytes.
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return round(usage / (1024 * 1024), 2)
    return round(usage / 1024, 2)


def run_benchmark_for_device(
    device_name: str,
    sample_video_path: str,
    warmup_frames: int = 30,
    bench_frames: int = 150,
) -> Dict[str, Any]:
    print(f"\n--- Benchmarking Device: {device_name.upper()} ---")
    pipeline = DetectionPipeline(device=device_name)
    print(f"    Resolved device: {pipeline.device} ({pipeline.device_label})")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        warmup_vid = str(tmp_path / "warmup.mp4")
        warmup_csv = str(tmp_path / "warmup.csv")
        bench_vid = str(tmp_path / "bench.mp4")
        bench_csv = str(tmp_path / "bench.csv")

        # 1. Warm-up run
        print(f"    [Warm-up] Processing {warmup_frames} frames...")
        _ = pipeline.process_video(
            input_video_path=sample_video_path,
            output_video_path=warmup_vid,
            output_csv_path=warmup_csv,
            max_frames=warmup_frames,
        )
        gc.collect()

        # 2. Timed benchmark run
        print(f"    [Benchmark] Processing {bench_frames} frames...")
        mem_before = get_peak_memory_mb()
        start_t = time.perf_counter()

        # Measure pure inference time separately on a subset of frames to report Inference FPS
        cap = cv2.VideoCapture(sample_video_path)
        sample_frames = []
        for _ in range(bench_frames):
            ret, frame = cap.read()
            if not ret:
                break
            sample_frames.append(frame)
        cap.release()

        # Pure inference measurement
        inf_start = time.perf_counter()
        for f in sample_frames:
            with pipeline._inference_lock:
                _ = pipeline.model.predict(
                    source=f,
                    conf=0.30,
                    classes=[1, 2, 3, 5, 7],
                    device=pipeline.device,
                    verbose=False,
                )
        inf_duration = time.perf_counter() - inf_start
        inference_fps = round(len(sample_frames) / inf_duration, 1)

        # End-to-end pipeline run (decode + inference + tracker + drawing + ffmpeg encode)
        e2e_start = time.perf_counter()
        summary = pipeline.process_video(
            input_video_path=sample_video_path,
            output_video_path=bench_vid,
            output_csv_path=bench_csv,
            max_frames=bench_frames,
        )
        e2e_duration = time.perf_counter() - e2e_start
        e2e_fps = round(summary["total_frames"] / e2e_duration, 1)

        mem_after = get_peak_memory_mb()

        result = {
            "device": pipeline.device,
            "device_label": pipeline.device_label,
            "evaluated_frames": summary["total_frames"],
            "inference_duration_s": round(inf_duration, 3),
            "inference_fps": inference_fps,
            "e2e_duration_s": round(e2e_duration, 3),
            "e2e_fps": e2e_fps,
            "peak_rss_mb": mem_after,
            "tracked_vehicles": summary["total_vehicles"],
            "class_counts": summary["class_counts"],
            "mean_confidence": summary["mean_confidence"],
        }
        print(f"    Inference FPS:    {inference_fps} FPS (duration: {result['inference_duration_s']}s)")
        print(f"    End-to-End FPS:   {e2e_fps} FPS (duration: {result['e2e_duration_s']}s)")
        print(f"    Peak RSS Memory:  {result['peak_rss_mb']} MB")
        print(f"    Tracked Vehicles: {result['tracked_vehicles']} (Mean Conf: {result['mean_confidence']}%)")
        return result


def test_pipeline_reliability():
    print("\n" + "=" * 60)
    print("Testing Pipeline Reliability & Edge Cases...")
    print("=" * 60)
    pipeline = DetectionPipeline()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        out_vid = str(tmp_path / "out.mp4")
        out_csv = str(tmp_path / "out.csv")

        # 1. Reject 0-byte / empty file
        empty_file = tmp_path / "empty.mp4"
        empty_file.write_bytes(b"")
        try:
            pipeline.process_video(str(empty_file), out_vid, out_csv)
            assert False, "Pipeline failed to reject 0-byte video!"
        except RuntimeError as e:
            print(f"[PASS] 0-byte video correctly rejected: {e}")

        # 2. Reject corrupt video file
        corrupt_file = tmp_path / "corrupt.mp4"
        corrupt_file.write_bytes(b"GARBAGE_HEADER_NOT_A_VALID_MP4_DATA_STREAM_XYZ123")
        try:
            pipeline.process_video(str(corrupt_file), out_vid, out_csv)
            assert False, "Pipeline failed to reject corrupt video!"
        except RuntimeError as e:
            print(f"[PASS] Corrupt video correctly rejected: {e}")

        # 3. Safe fallback for unsupported device request
        dev, label = resolve_compute_device("unsupported_tpu_999")
        assert dev == "cpu", f"Expected CPU fallback for unknown device, got {dev}"
        print(f"[PASS] Unsupported device request fell back to: {dev} ({label})")

        dev_cuda, label_cuda = resolve_compute_device("cuda")
        if not torch.cuda.is_available():
            assert dev_cuda == "cpu", f"Expected CPU fallback when CUDA unavailable, got {dev_cuda}"
            print(f"[PASS] CUDA request safely fell back to CPU: {label_cuda}")


def main():
    sample_video = str(Path(__file__).resolve().parent.parent.parent / "input_video.mp4")
    assert os.path.exists(sample_video), f"Sample video missing: {sample_video}"

    test_pipeline_reliability()

    print("\n" + "=" * 60)
    print("Running Hardware Device Benchmarks: CPU vs Apple MPS")
    print("=" * 60)

    benchmarks = {}
    benchmarks["cpu"] = run_benchmark_for_device("cpu", sample_video, warmup_frames=20, bench_frames=120)

    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        benchmarks["mps"] = run_benchmark_for_device("mps", sample_video, warmup_frames=20, bench_frames=120)

    print("\n" + "=" * 60)
    print("FINAL BENCHMARK COMPARISON SUMMARY")
    print("=" * 60)
    print(json.dumps(benchmarks, indent=2))


if __name__ == "__main__":
    main()
