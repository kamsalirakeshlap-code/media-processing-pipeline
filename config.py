import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)
    UPLOAD_DIR = Path(os.environ.get("MEDIA_UPLOAD_DIR", BASE_DIR / "uploads"))
    OUTPUT_DIR = Path(os.environ.get("MEDIA_OUTPUT_DIR", BASE_DIR / "outputs"))
    THUMBNAIL_DIR = Path(os.environ.get("MEDIA_THUMBNAIL_DIR", BASE_DIR / "thumbnails"))
    MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", 500 * 1024 * 1024))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_BYTES + 1024 * 1024
    FFMPEG_BINARY = os.environ.get("FFMPEG_BINARY", "ffmpeg")
    FFPROBE_BINARY = os.environ.get("FFPROBE_BINARY", "ffprobe")
    PROCESSING_TIMEOUT_SECONDS = int(os.environ.get("PROCESSING_TIMEOUT_SECONDS", 3600))
    PROBE_TIMEOUT_SECONDS = int(os.environ.get("PROBE_TIMEOUT_SECONDS", 30))
