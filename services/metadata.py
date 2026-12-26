import json
import logging
import math
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from services.errors import DependencyError, InvalidMediaError, ProcessingError


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MediaMetadata:
    duration: float
    width: int
    height: int
    has_audio: bool
    format_name: str
    file_size: int

    def to_dict(self):
        return asdict(self)


def probe_media(path, ffprobe_binary="ffprobe", timeout=30):
    command = [
        ffprobe_binary,
        "-v",
        "error",
        "-show_entries",
        "format=duration,format_name,size:stream=codec_type,width,height",
        "-of",
        "json",
        str(path),
    ]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False
        )
    except FileNotFoundError as exc:
        raise DependencyError(
            "FFprobe is not installed or is not available on PATH. Install FFmpeg and restart the application."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise ProcessingError("Media inspection timed out. Try a shorter or smaller video.") from exc

    if result.returncode != 0:
        logger.warning("FFprobe rejected an input file: %s", result.stderr[-1000:])
        raise InvalidMediaError(
            "This file could not be read as a video. Check that it is a valid, supported media file."
        )

    try:
        data = json.loads(result.stdout)
        streams = data["streams"]
        video_stream = next(stream for stream in streams if stream.get("codec_type") == "video")
        width = int(video_stream["width"])
        height = int(video_stream["height"])
        duration = float(data["format"]["duration"])
        file_size = Path(path).stat().st_size
    except (KeyError, StopIteration, TypeError, ValueError, json.JSONDecodeError, OSError) as exc:
        raise InvalidMediaError(
            "This file is missing valid video metadata or contains no video stream."
        ) from exc

    if (
        width <= 0
        or height <= 0
        or not math.isfinite(duration)
        or duration <= 0
        or file_size <= 0
    ):
        raise InvalidMediaError("The video has invalid dimensions, duration, or file contents.")

    return MediaMetadata(
        duration=duration,
        width=width,
        height=height,
        has_audio=any(stream.get("codec_type") == "audio" for stream in streams),
        format_name=str(data.get("format", {}).get("format_name", "unknown")),
        file_size=file_size,
    )
