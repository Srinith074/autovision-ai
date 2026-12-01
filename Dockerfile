# ==============================================================================
# AutoVision AI - Production Container
# Modern multi-stage / slim deployment for FastAPI, PyTorch (CPU), and YOLOv8
# ==============================================================================

FROM python:3.11-slim

# Prevent Python from writing .pyc files and enable unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive \
    PORT=8000 \
    AUTOVISION_ENV=production \
    COMPUTE_DEVICE=cpu \
    TRUST_PROXY_HEADERS=true \
    MODEL_PATH=/app/models/yolov8n.pt

# Install minimal system dependencies (FFmpeg with libx264 is provided by imageio-ffmpeg)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root system user for security compliance
RUN groupadd -g 10001 autovision && \
    useradd -u 10001 -g autovision -s /bin/bash -m appuser

WORKDIR /app

# Upgrade pip and install CPU-optimized PyTorch wheels first to minimize image footprint
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

# Copy and install application requirements, then ensure only opencv-python-headless is installed
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt && \
    pip uninstall -y opencv-python && \
    pip install --no-cache-dir --no-deps --force-reinstall "opencv-python-headless>=4.9.0"

# Copy backend source code and benchmark input video
COPY backend /app/backend
COPY input_video.mp4 /app/input_video.mp4

# Create ephemeral runtime directories, pre-cache yolov8n.pt, and assign ownership to non-root user
RUN mkdir -p /app/uploads /app/outputs/videos /app/reports /app/models && \
    python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')" && \
    mv /app/yolov8n.pt /app/models/yolov8n.pt && \
    chown -R appuser:autovision /app

# Switch to unprivileged user
USER appuser

# Healthcheck verifying FastAPI server availability
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -f http://127.0.0.1:${PORT:-8000}/api/health || exit 1

EXPOSE 8000

# Run single-worker Uvicorn (bounded concurrency model for predictable memory allocation)
CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
