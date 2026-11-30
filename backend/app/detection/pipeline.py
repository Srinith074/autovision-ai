"""
AutoVision AI - Deep Learning Detection & Tracking Pipeline
Processes traffic video streams using Ultralytics YOLOv8 with an isolated,
session-independent ByteTrack multi-object tracker, confidence-weighted class
voting, Apple MPS / CUDA / CPU device selection, and browser-compatible H.264
faststart video encoding.
"""
import csv
import gc
import logging
import math
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np
import torch
from ultralytics import YOLO
from ultralytics.trackers.track import (
    BYTETracker,
    IterableSimpleNamespace,
    YAML,
    check_yaml,
)

logger = logging.getLogger("autovision.pipeline")

# Supported COCO vehicle classes (COCO IDs: 2=car, 3=motorcycle, 5=bus, 7=truck, 1=bicycle)
SUPPORTED_CLASSES: Dict[int, str] = {
    2: "Car",
    3: "Motorcycle",
    5: "Bus",
    7: "Truck",
    1: "Bicycle",
}

# High-contrast BGR color palette for command-center annotations
CLASS_COLORS: Dict[str, Tuple[int, int, int]] = {
    "Car": (255, 128, 0),        # Vibrant Blue
    "Truck": (0, 200, 255),      # Amber
    "Bus": (0, 255, 128),        # Lime
    "Motorcycle": (255, 0, 200), # Magenta
    "Bicycle": (0, 255, 255),     # Yellow
}

BYTETRACK_CONFIG_PATH = Path(__file__).resolve().parent / "bytetrack.yaml"


def resolve_compute_device(preference: Optional[str] = None) -> Tuple[str, str]:
    """
    Resolve PyTorch compute device from preference ('auto', 'cpu', 'mps', 'cuda').
    Returns a tuple of (device_string, display_label).
    Gracefully falls back to CPU if requested accelerator is unavailable or fails verification.
    """
    pref = (preference or os.environ.get("AUTOVISION_DEVICE", "auto")).strip().lower()

    if pref == "cuda":
        if torch.cuda.is_available():
            name = torch.cuda.get_device_name(0) if torch.cuda.device_count() > 0 else "CUDA GPU"
            return "cuda", f"CUDA GPU ({name})"
        logger.warning("CUDA requested but not available. Falling back to CPU.")
        return "cpu", "CPU (CUDA unavailable)"

    if pref in ("mps", "apple_mps", "apple mps"):
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            try:
                test_tensor = torch.zeros((1, 1), device="mps")
                _ = test_tensor + 1
                return "mps", "Apple Silicon GPU (MPS)"
            except Exception as exc:
                logger.warning("Apple MPS verification failed (%s). Falling back to CPU.", exc)
                return "cpu", "CPU (MPS verification failed)"
        logger.warning("Apple MPS requested but not available. Falling back to CPU.")
        return "cpu", "CPU (MPS unavailable)"

    if pref == "cpu":
        return "cpu", "CPU"

    if pref != "auto":
        logger.warning("Unrecognized compute device '%s'. Safely falling back to CPU.", pref)
        return "cpu", f"CPU (unsupported: {pref})"

    # Default: 'auto' (CUDA -> MPS -> CPU)
    if torch.cuda.is_available():
        name = torch.cuda.get_device_name(0) if torch.cuda.device_count() > 0 else "CUDA GPU"
        return "cuda", f"CUDA GPU ({name})"

    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        try:
            test_tensor = torch.zeros((1, 1), device="mps")
            _ = test_tensor + 1
            return "mps", "Apple Silicon GPU (MPS)"
        except Exception as exc:
            logger.debug("MPS auto-probe skipped: %s", exc)

    return "cpu", "CPU"


class H264VideoEncoder:
    """
    Browser-compatible video encoder using FFmpeg directly via piped rawvideo frames
    with libx264, yuv420p pixel format, and +faststart metadata. Falls back to
    OpenCV's VideoWriter if FFmpeg is unavailable.
    """

    def __init__(self, output_path: str, width: int, height: int, fps: float):
        self.output_path = output_path
        self.width = width
        self.height = height
        self.fps = fps
        self.backend: str = "none"
        self._proc: Optional[subprocess.Popen] = None
        self._cv2_writer: Optional[cv2.VideoWriter] = None

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        self._initialize_encoder()

    def _find_ffmpeg(self) -> Optional[str]:
        system_exe = shutil.which("ffmpeg")
        if system_exe:
            return system_exe
        try:
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            return None

    def _initialize_encoder(self) -> None:
        ffmpeg_exe = self._find_ffmpeg()
        if ffmpeg_exe:
            cmd = [
                ffmpeg_exe,
                "-y",
                "-f", "rawvideo",
                "-vcodec", "rawvideo",
                "-s", f"{self.width}x{self.height}",
                "-pix_fmt", "bgr24",
                "-r", str(self.fps),
                "-i", "-",
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-preset", "veryfast",
                "-movflags", "+faststart",
                self.output_path,
            ]
            try:
                self._proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                if self._proc.poll() is None:
                    self.backend = "ffmpeg_h264"
                    logger.debug("Initialized FFmpeg H.264 faststart video encoder: %s", self.output_path)
                    return
            except Exception as exc:
                logger.warning("Failed to start FFmpeg subprocess: %s", exc)
                self._proc = None

        # Fallback 1: OpenCV with avc1 (native H.264)
        for fourcc_tag in ("avc1", "H264", "mp4v"):
            writer = cv2.VideoWriter(
                self.output_path,
                cv2.VideoWriter_fourcc(*fourcc_tag),
                self.fps,
                (self.width, self.height),
            )
            if writer.isOpened():
                self._cv2_writer = writer
                self.backend = f"opencv_{fourcc_tag}"
                logger.info("Initialized OpenCV VideoWriter with codec '%s'", fourcc_tag)
                return
            writer.release()

        raise RuntimeError(f"Failed to initialize any compatible video writer for {self.output_path}")

    def write_frame(self, frame_bgr: np.ndarray) -> None:
        if self.backend == "ffmpeg_h264" and self._proc and self._proc.stdin:
            try:
                self._proc.stdin.write(frame_bgr.tobytes())
                return
            except BrokenPipeError:
                err = self._proc.stderr.read().decode("utf-8", errors="replace") if self._proc.stderr else ""
                logger.error("FFmpeg encoder stdin broken pipe: %s", err)
                raise RuntimeError(f"FFmpeg encoding pipe terminated unexpectedly: {err}")
        elif self._cv2_writer:
            self._cv2_writer.write(frame_bgr)
            return

        raise RuntimeError("Video encoder is not in an active writing state.")

    def close(self) -> None:
        if self.backend == "ffmpeg_h264" and self._proc:
            if self._proc.stdin:
                try:
                    self._proc.stdin.close()
                except OSError:
                    pass
            stderr_bytes = b""
            if self._proc.stderr:
                try:
                    stderr_bytes = self._proc.stderr.read()
                except OSError:
                    pass
            self._proc.wait()
            if self._proc.returncode != 0:
                err_msg = stderr_bytes.decode("utf-8", errors="replace")
                logger.error("FFmpeg process exited with code %s: %s", self._proc.returncode, err_msg)
                raise RuntimeError(f"FFmpeg encoding failed (exit {self._proc.returncode}): {err_msg[:200]}")
            self._proc = None
        elif self._cv2_writer:
            self._cv2_writer.release()
            self._cv2_writer = None

        if not os.path.exists(self.output_path) or os.path.getsize(self.output_path) == 0:
            raise RuntimeError(f"Encoded output video is missing or zero bytes: {self.output_path}")


class DetectionPipeline:
    """
    Autonomous Vehicle Detection Pipeline.
    Encapsulates YOLOv8 inference, thread-safe model evaluation, isolated ByteTrack
    multi-object tracking, confidence-weighted class voting, and faststart H.264
    video encoding.
    """

    def __init__(self, model_path: Optional[str] = None, device: Optional[str] = None):
        if not model_path:
            model_path = os.environ.get("MODEL_PATH", "models/yolov8n.pt")

        if not os.path.exists(model_path):
            if os.path.exists("yolov8n.pt"):
                model_path = "yolov8n.pt"
            elif Path(model_path).name.endswith(".pt"):
                model_path = Path(model_path).name

        self.device, self.device_label = resolve_compute_device(device)
        logger.info("Initializing YOLOv8 model '%s' on %s (%s)", model_path, self.device, self.device_label)
        self.model = YOLO(model_path)
        self._inference_lock = threading.Lock()

        # Load ByteTrack configuration
        if BYTETRACK_CONFIG_PATH.exists():
            cfg_path = str(BYTETRACK_CONFIG_PATH)
        else:
            cfg_path = check_yaml("bytetrack.yaml")
        cfg_dict = YAML.load(cfg_path)
        cfg_dict["device"] = "cpu"  # ByteTrack Kalman filters execute on CPU
        self.tracker_cfg = IterableSimpleNamespace(**cfg_dict)
        logger.info("Configured ByteTrack with '%s'", cfg_path)

    def _create_isolated_tracker(self) -> BYTETracker:
        """Instantiate a completely fresh BYTETracker with track IDs starting at 1."""
        return BYTETracker(args=self.tracker_cfg)

    def process_video(
        self,
        input_video_path: str,
        output_video_path: str,
        output_csv_path: str,
        conf_threshold: float = 0.30,
        min_track_frames: int = 3,
        max_frames: Optional[int] = None,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        should_stop: Optional[Callable[[], bool]] = None,
    ) -> Dict[str, Any]:
        """
        Executes frame-by-frame YOLOv8 detection and isolated ByteTrack tracking.
        Writes browser-compatible H.264 faststart MP4 video and structured CSV results.
        """
        cap = cv2.VideoCapture(input_video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Could not open input video: {input_video_path}")

        frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        fps = raw_fps if (math.isfinite(raw_fps) and 1.0 <= raw_fps <= 240.0) else 24.0
        reported_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if max_frames and max_frames > 0:
            total_frames_target = min(reported_frames, max_frames) if reported_frames > 0 else max_frames
        else:
            total_frames_target = reported_frames

        if frame_w <= 0 or frame_h <= 0:
            cap.release()
            raise RuntimeError(f"Invalid video dimensions ({frame_w}x{frame_h}) in {input_video_path}")

        # Initialize fresh per-session tracker instance
        tracker = self._create_isolated_tracker()

        # Target class IDs
        target_class_ids = list(SUPPORTED_CLASSES.keys())

        # Tracking state accumulators
        tracked_vehicles: Dict[int, Dict[str, Any]] = {}
        frame_idx = 0
        start_time = time.time()

        # Initialize browser-compatible H.264 video encoder
        encoder = H264VideoEncoder(
            output_path=output_video_path,
            width=frame_w,
            height=frame_h,
            fps=fps,
        )

        try:
            while cap.isOpened():
                if should_stop and should_stop():
                    logger.info("Video processing cancellation requested.")
                    break

                if max_frames and frame_idx >= max_frames:
                    break

                ret, frame = cap.read()
                if not ret or frame is None:
                    break

                frame_idx += 1

                # 1. Thread-safe PyTorch YOLO inference (shared model)
                with self._inference_lock:
                    results = self.model.predict(
                        source=frame,
                        conf=conf_threshold,
                        classes=target_class_ids,
                        verbose=False,
                        device=self.device,
                    )

                # 2. Extract bounding boxes and update per-session ByteTrack
                det = results[0].boxes.cpu().numpy()
                tracks = tracker.update(det, frame)

                annotated_frame = frame.copy()

                # Process active tracks in current frame
                if len(tracks) > 0:
                    for trk in tracks:
                        x1, y1, x2, y2 = [int(v) for v in trk[:4]]
                        track_id = int(trk[4])
                        conf = float(trk[5])
                        cls_id = int(trk[6])
                        observed_cls = SUPPORTED_CLASSES.get(cls_id, "Vehicle")

                        # Register or update tracked vehicle
                        if track_id not in tracked_vehicles:
                            tracked_vehicles[track_id] = {
                                "track_id": track_id,
                                "confidences": [conf],
                                "class_votes": {observed_cls: conf},
                                "first_frame": frame_idx,
                                "last_frame": frame_idx,
                                "first_timestamp": round((frame_idx - 1) / fps, 3),
                                "last_timestamp": round((frame_idx - 1) / fps, 3),
                            }
                        else:
                            v = tracked_vehicles[track_id]
                            v["confidences"].append(conf)
                            v["class_votes"][observed_cls] = v["class_votes"].get(observed_cls, 0.0) + conf
                            v["last_frame"] = frame_idx
                            v["last_timestamp"] = round((frame_idx - 1) / fps, 3)

                        # Dynamic best voted class for current frame rendering
                        current_best_class = max(
                            tracked_vehicles[track_id]["class_votes"],
                            key=tracked_vehicles[track_id]["class_votes"].get,
                        )

                        # Draw bounding box
                        color = CLASS_COLORS.get(current_best_class, (0, 255, 0))
                        cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2, cv2.LINE_AA)

                        # Draw vehicle label badge
                        badge_label = f"#{track_id} {current_best_class.upper()} {int(conf * 100)}%"
                        (tw, th), _ = cv2.getTextSize(badge_label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
                        badge_y1 = max(0, y1 - th - 8)
                        cv2.rectangle(annotated_frame, (x1, badge_y1), (x1 + tw + 8, y1), (15, 23, 42), -1)
                        cv2.rectangle(annotated_frame, (x1, badge_y1), (x1 + tw + 8, y1), color, 1)
                        cv2.putText(
                            annotated_frame,
                            badge_label,
                            (x1 + 4, y1 - 4),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.45,
                            (255, 255, 255),
                            1,
                            cv2.LINE_AA,
                        )

                # Compute running class counts for HUD overlay
                running_class_counts = {"Car": 0, "Truck": 0, "Bus": 0, "Motorcycle": 0, "Bicycle": 0}
                for v in tracked_vehicles.values():
                    if len(v["confidences"]) >= min_track_frames:
                        voted_c = max(v["class_votes"], key=v["class_votes"].get)
                        if voted_c in running_class_counts:
                            running_class_counts[voted_c] += 1

                total_valid_vehicles = sum(running_class_counts.values())

                # Overlay command-center HUD panel (top-left)
                hud_w, hud_h = 250, 92
                cv2.rectangle(annotated_frame, (10, 10), (10 + hud_w, 10 + hud_h), (11, 17, 32), -1)
                cv2.rectangle(annotated_frame, (10, 10), (10 + hud_w, 10 + hud_h), (30, 41, 59), 1)

                cv2.putText(
                    annotated_frame,
                    f"AutoVision AI [{self.device.upper()}]",
                    (20, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.46,
                    (6, 182, 212),
                    1,
                    cv2.LINE_AA,
                )
                cv2.putText(
                    annotated_frame,
                    f"Unique Tracked: {total_valid_vehicles}",
                    (20, 52),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.52,
                    (255, 255, 255),
                    1,
                    cv2.LINE_AA,
                )
                counts_line = (
                    f"C:{running_class_counts['Car']} T:{running_class_counts['Truck']} "
                    f"B:{running_class_counts['Bus']} M:{running_class_counts['Motorcycle']} "
                    f"BK:{running_class_counts['Bicycle']}"
                )
                cv2.putText(
                    annotated_frame,
                    counts_line,
                    (20, 72),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.36,
                    (148, 163, 184),
                    1,
                    cv2.LINE_AA,
                )
                hud_status = f"Frame: {frame_idx}/{max(total_frames_target, frame_idx)}"
                cv2.putText(
                    annotated_frame,
                    hud_status,
                    (20, 88),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.34,
                    (100, 116, 139),
                    1,
                    cv2.LINE_AA,
                )

                encoder.write_frame(annotated_frame)

                # Periodic progress callback
                if progress_callback and (
                    frame_idx % 10 == 0 or (total_frames_target > 0 and frame_idx == total_frames_target)
                ):
                    elapsed = time.time() - start_time
                    current_fps = round(frame_idx / elapsed, 1) if elapsed > 0 else 0.0
                    denom = total_frames_target if total_frames_target > 0 else frame_idx
                    progress_pct = min(100.0, round((frame_idx / denom) * 100, 1))
                    progress_callback({
                        "processed_frames": frame_idx,
                        "total_frames": max(reported_frames, frame_idx),
                        "progress_percent": progress_pct,
                        "current_fps": current_fps,
                        "total_vehicles": total_valid_vehicles,
                        "class_counts": running_class_counts.copy(),
                    })

        finally:
            cap.release()
            try:
                encoder.close()
            except Exception as enc_err:
                logger.error("Error closing video encoder: %s", enc_err)
                if frame_idx == 0:
                    raise

        if frame_idx == 0:
            for p in (output_video_path, output_csv_path):
                try:
                    Path(p).unlink(missing_ok=True)
                except OSError:
                    pass
            raise RuntimeError(f"Video '{input_video_path}' contains zero decodable frames.")

        total_duration = time.time() - start_time
        overall_fps = round(frame_idx / total_duration, 1) if total_duration > 0 else 0.0

        # Filter tracks by minimum frame persistence to eliminate single-frame spurious noise
        final_valid_tracks: Dict[int, Dict[str, Any]] = {}
        for tid, v in tracked_vehicles.items():
            if len(v["confidences"]) >= min_track_frames:
                final_cls = max(v["class_votes"], key=v["class_votes"].get)
                final_valid_tracks[tid] = {
                    "track_id": tid,
                    "class": final_cls,
                    "confidences": v["confidences"],
                    "mean_confidence": round(float(np.mean(v["confidences"])) * 100, 1),
                    "first_frame": v["first_frame"],
                    "last_frame": v["last_frame"],
                    "observed_frames": len(v["confidences"]),
                    "duration_frames": v["last_frame"] - v["first_frame"] + 1,
                    "first_timestamp": v["first_timestamp"],
                    "last_timestamp": v["last_timestamp"],
                }

        # Calculate finalized class counts
        final_class_counts: Dict[str, int] = {
            "Car": 0, "Truck": 0, "Bus": 0, "Motorcycle": 0, "Bicycle": 0
        }
        all_confs: List[float] = []
        for v in final_valid_tracks.values():
            cls_name = v["class"]
            if cls_name in final_class_counts:
                final_class_counts[cls_name] += 1
            all_confs.extend(v["confidences"])

        total_unique_vehicles = len(final_valid_tracks)
        overall_mean_conf = round(float(np.mean(all_confs)) * 100, 1) if all_confs else 0.0

        # Export structured CSV report with accurate tracking duration vs observed frames
        os.makedirs(os.path.dirname(os.path.abspath(output_csv_path)), exist_ok=True)
        with open(output_csv_path, "w", newline="", encoding="utf-8") as f:
            writer_csv = csv.writer(f)
            writer_csv.writerow([
                "Vehicle ID",
                "Vehicle Class",
                "Mean Confidence (%)",
                "First Seen Frame",
                "Last Seen Frame",
                "Observed Frame Count",
                "Tracking Duration (Frames)",
                "First Seen Timestamp (s)",
                "Last Seen Timestamp (s)",
            ])
            for tid in sorted(final_valid_tracks.keys()):
                v = final_valid_tracks[tid]
                writer_csv.writerow([
                    v["track_id"],
                    v["class"],
                    v["mean_confidence"],
                    v["first_frame"],
                    v["last_frame"],
                    v["observed_frames"],
                    v["duration_frames"],
                    f"{v['first_timestamp']:.2f}",
                    f"{v['last_timestamp']:.2f}",
                ])

        # Force Python garbage collection to bound peak RAM
        gc.collect()

        return {
            "total_frames": frame_idx,
            "duration_seconds": round(total_duration, 1),
            "fps": overall_fps,
            "total_vehicles": total_unique_vehicles,
            "class_counts": final_class_counts,
            "mean_confidence": overall_mean_conf,
            "tracked_vehicles": [
                {
                    "track_id": tid,
                    "class": v["class"],
                    "confidence": v["mean_confidence"],
                    "first_frame": v["first_frame"],
                    "last_frame": v["last_frame"],
                    "observed_frames": v["observed_frames"],
                    "duration_frames": v["duration_frames"],
                    "first_timestamp": v["first_timestamp"],
                    "last_timestamp": v["last_timestamp"],
                }
                for tid, v in sorted(final_valid_tracks.items())
            ],
            "encoder_backend": encoder.backend,
            "device": self.device,
            "device_label": self.device_label,
        }
