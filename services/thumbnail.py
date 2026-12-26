import logging
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from services.errors import DependencyError, ProcessingError


logger = logging.getLogger(__name__)


def generate_thumbnail(
    source, destination, timestamp, ffmpeg_binary="ffmpeg", timeout=300
):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    command = [
        ffmpeg_binary,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        f"{timestamp:.3f}",
        "-i",
        str(source),
        "-frames:v",
        "1",
        "-vf",
        "scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2:color=black",
        "-q:v",
        "3",
    ]
    temporary = tempfile.NamedTemporaryFile(
        prefix=f".{destination.stem}_", suffix=".jpg", dir=destination.parent, delete=False
    )
    temporary_path = Path(temporary.name)
    temporary.close()
    command.append(str(temporary_path))

    try:
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=timeout, check=False
            )
        except FileNotFoundError as exc:
            raise DependencyError(
                "FFmpeg is not installed or is not available on PATH. Install FFmpeg and restart the application."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise ProcessingError("Thumbnail generation timed out.") from exc
        except OSError as exc:
            raise ProcessingError("The thumbnail could not be generated due to a local file error.") from exc

        if result.returncode != 0:
            logger.warning("FFmpeg thumbnail extraction failed: %s", result.stderr[-1000:])
            raise ProcessingError(
                "A thumbnail could not be extracted from this video. Try a different timestamp."
            )

        try:
            with Image.open(temporary_path) as image:
                image.verify()
            with Image.open(temporary_path) as image:
                image = image.convert("RGB")
                image.thumbnail((640, 360), Image.Resampling.LANCZOS)
                image.save(temporary_path, format="JPEG", quality=88, optimize=True)
        except (OSError, UnidentifiedImageError) as exc:
            raise ProcessingError("The video did not produce a valid thumbnail image.") from exc

        if temporary_path.stat().st_size == 0:
            raise ProcessingError("The video did not produce a valid thumbnail image.")
        os.replace(temporary_path, destination)
    finally:
        temporary_path.unlink(missing_ok=True)

    return destination
