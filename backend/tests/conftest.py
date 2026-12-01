"""
AutoVision AI - Pytest Configuration and Shared Test Fixtures
Provides isolated FastAPI TestClient, synthetic video generators, and clean environments.
"""
import os
import sys
import tempfile
from pathlib import Path
from typing import Generator

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

# Ensure repo root and backend directory are in sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Ensure testing environment configuration
os.environ["AUTOVISION_ENV"] = "testing"
os.environ["COMPUTE_DEVICE"] = "cpu"

import backend.app.main as app_main


@pytest.fixture(scope="session")
def test_client() -> Generator[TestClient, None, None]:
    """Provide a thread-safe FastAPI TestClient for in-process testing."""
    with TestClient(app_main.app) as client:
        yield client


@pytest.fixture
def synthetic_video_factory(tmp_path: Path):
    """Factory fixture returning a path to a synthetically generated valid MP4 file."""
    def _create_video(
        filename: str = "synthetic.mp4",
        frames: int = 10,
        width: int = 160,
        height: int = 120,
        fps: float = 24.0,
    ) -> Path:
        out_path = tmp_path / filename
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(out_path), fourcc, fps, (width, height))
        assert writer.isOpened(), f"Failed to initialize VideoWriter for {out_path}"
        for i in range(frames):
            # Generate deterministic colored pattern with moving rect to simulate motion
            img = np.full((height, width, 3), (i * 25 % 255, 120, 180), dtype=np.uint8)
            cv2.rectangle(img, (10 + i * 2, 10), (40 + i * 2, 40), (255, 255, 255), -1)
            writer.write(img)
        writer.release()
        return out_path

    return _create_video


@pytest.fixture
def corrupt_video_file(tmp_path: Path) -> Path:
    """Provide a path to a corrupt video file (invalid header/truncated)."""
    corrupt_path = tmp_path / "corrupt.mp4"
    corrupt_path.write_bytes(b"\x00\x00\x00\x18ftypmp42corruptcontentwithoutatoms")
    return corrupt_path


@pytest.fixture
def empty_file(tmp_path: Path) -> Path:
    """Provide a path to an empty 0-byte file."""
    empty_path = tmp_path / "empty.mp4"
    empty_path.write_bytes(b"")
    return empty_path
