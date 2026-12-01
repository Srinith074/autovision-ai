"""
AutoVision AI - Controlled Hardware Performance Benchmark Suite
Executes multi-run controlled benchmarks comparing CPU vs Apple Silicon GPU (MPS)
under identical parameters:
- Video: input_video.mp4 (640x352, 24.0 FPS)
- Model: yolov8n.pt (singleton weights)
- Confidence Threshold: 0.30
- Warm-up: 1 run (50 frames)
- Measured Runs: 3 runs per device
- Measures: Inference-only FPS, End-to-End FPS, Duration (s), Peak RSS (MB)
Computes median, minimum, maximum, and inter-run variance.
"""
import gc
import json
import os
import resource
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

import cv2
import torch

# Ensure backend directory is in sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.detection.pipeline import DetectionPipeline


def get_peak_rss_mb() -> float:
    """Return peak process RSS in megabytes."""
    raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return round(raw / (1024 * 1024), 2)
    return round(raw / 1024, 2)


def run_single_benchmark(
    device: str,
    video_path: str,
    frames: int,
    conf_threshold: float = 0.30,
) -> Dict[str, Any]:
    """Execute a single benchmark run and return performance metrics."""
    gc.collect()
    if device == "mps" and torch.backends.mps.is_available():
        torch.mps.empty_cache()

    pipeline = DetectionPipeline(device=device)

    # 1. Measure pure inference-only speed on decoded video frames
    cap = cv2.VideoCapture(video_path)
    decoded_frames = []
    count = 0
    while cap.isOpened() and count < frames:
        ret, frame = cap.read()
        if not ret or frame is None:
            break
        decoded_frames.append(frame)
        count += 1
    cap.release()

    # Inference timing
    infer_start = time.perf_counter()
    for f in decoded_frames:
        pipeline.model.predict(
            source=f,
            conf=conf_threshold,
            classes=[1, 2, 3, 5, 7],
            verbose=False,
            device=device,
        )
    infer_duration = time.perf_counter() - infer_start
    infer_fps = round(len(decoded_frames) / infer_duration, 2) if infer_duration > 0 else 0.0

    # 2. Measure end-to-end pipeline speed (decode + inference + ByteTrack + HUD + FFmpeg H.264)
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_vid = os.path.join(tmp_dir, "bench_out.mp4")
        out_csv = os.path.join(tmp_dir, "bench_out.csv")

        e2e_start = time.perf_counter()
        summary = pipeline.process_video(
            input_video_path=video_path,
            output_video_path=out_vid,
            output_csv_path=out_csv,
            conf_threshold=conf_threshold,
            max_frames=frames,
        )
        e2e_duration = time.perf_counter() - e2e_start

    processed_frames = summary["total_frames"]
    e2e_fps = round(processed_frames / e2e_duration, 2) if e2e_duration > 0 else 0.0

    return {
        "processed_frames": processed_frames,
        "inference_duration_s": round(infer_duration, 3),
        "inference_fps": infer_fps,
        "e2e_duration_s": round(e2e_duration, 3),
        "e2e_fps": e2e_fps,
        "peak_rss_mb": get_peak_rss_mb(),
        "total_vehicles": summary["total_vehicles"],
        "class_counts": summary["class_counts"],
        "mean_confidence": summary["mean_confidence"],
    }


def benchmark_device(
    device: str,
    video_path: str,
    eval_frames: int = 300,
    warmup_frames: int = 50,
    measured_runs: int = 3,
) -> Dict[str, Any]:
    print(f"\n{'=' * 60}")
    print(f"BENCHMARKING DEVICE: {device.upper()} ({measured_runs} measured runs, {eval_frames} frames/run)")
    print(f"{'=' * 60}")

    # 1. Warm-up run
    print(f"[Warmup] Executing 1 warm-up run ({warmup_frames} frames)...")
    warmup_res = run_single_benchmark(device, video_path, frames=warmup_frames)
    print(f"         Warmup complete: {warmup_res['inference_fps']} Inference FPS | {warmup_res['e2e_fps']} E2E FPS")

    # 2. Measured runs
    runs: List[Dict[str, Any]] = []
    for i in range(measured_runs):
        print(f"[Run {i+1}/{measured_runs}] Processing {eval_frames} frames...")
        res = run_single_benchmark(device, video_path, frames=eval_frames)
        runs.append(res)
        print(
            f"         Inference: {res['inference_fps']} FPS ({res['inference_duration_s']}s) | "
            f"E2E: {res['e2e_fps']} FPS ({res['e2e_duration_s']}s) | "
            f"RSS: {res['peak_rss_mb']} MB"
        )

    # 3. Aggregate statistics
    inf_fps_list = [r["inference_fps"] for r in runs]
    e2e_fps_list = [r["e2e_fps"] for r in runs]
    e2e_dur_list = [r["e2e_duration_s"] for r in runs]
    inf_dur_list = [r["inference_duration_s"] for r in runs]
    rss_list = [r["peak_rss_mb"] for r in runs]

    return {
        "device": device,
        "runs_count": measured_runs,
        "frames_per_run": eval_frames,
        "inference_fps": {
            "median": round(statistics.median(inf_fps_list), 2),
            "min": round(min(inf_fps_list), 2),
            "max": round(max(inf_fps_list), 2),
            "values": inf_fps_list,
        },
        "e2e_fps": {
            "median": round(statistics.median(e2e_fps_list), 2),
            "min": round(min(e2e_fps_list), 2),
            "max": round(max(e2e_fps_list), 2),
            "values": e2e_fps_list,
        },
        "e2e_duration_s": {
            "median": round(statistics.median(e2e_dur_list), 2),
            "min": round(min(e2e_dur_list), 2),
            "max": round(max(e2e_dur_list), 2),
        },
        "inference_duration_s": {
            "median": round(statistics.median(inf_dur_list), 2),
            "min": round(min(inf_dur_list), 2),
            "max": round(max(inf_dur_list), 2),
        },
        "peak_rss_mb": max(rss_list),
        "tracked_vehicles": runs[0]["total_vehicles"],
        "class_counts": runs[0]["class_counts"],
        "mean_confidence": runs[0]["mean_confidence"],
    }


def main():
    sample_video = REPO_ROOT / "input_video.mp4"
    if not sample_video.exists():
        print(f"Error: {sample_video} not found", file=sys.stderr)
        sys.exit(1)

    print("AutoVision AI - Multi-Run Controlled Benchmark Suite")
    print(f"Video: {sample_video.name} (905 frames, 640x352)")
    print(f"PyTorch Version: {torch.__version__}")
    print(f"MPS Available: {torch.backends.mps.is_available()}")

    eval_frames = 300  # 300 frames per run across 3 runs for high precision
    results = {}

    results["cpu"] = benchmark_device("cpu", str(sample_video), eval_frames=eval_frames, measured_runs=3)

    if torch.backends.mps.is_available():
        results["mps"] = benchmark_device("mps", str(sample_video), eval_frames=eval_frames, measured_runs=3)

    print("\n" + "=" * 60)
    print("CONTROLLED BENCHMARK SUMMARY (Median Results across 3 Runs)")
    print("=" * 60)
    print(json.dumps(results, indent=2))

    out_json = REPO_ROOT / "docs" / "benchmark_results.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(results, indent=2))
    print(f"\nSaved structured benchmark results to: {out_json}")


if __name__ == "__main__":
    main()
