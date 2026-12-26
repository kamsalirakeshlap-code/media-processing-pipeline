import logging
import os
import subprocess
import tempfile
from pathlib import Path

from services.errors import DependencyError, ProcessingError
from services.optimizer import QUALITY_PRESETS, build_video_filter


logger = logging.getLogger(__name__)


def transcode_video(
    source,
    destination,
    metadata,
    quality="balanced",
    resolution="original",
    bitrate_kbps=None,
    reels=False,
    reels_mode="fit",
    allow_upscale=False,
    ffmpeg_binary="ffmpeg",
    timeout=3600,
):
    if quality not in QUALITY_PRESETS:
        raise ProcessingError("Choose a valid video quality preset.")
    if resolution not in ("original", *("1080p", "720p", "480p")):
        raise ProcessingError("Choose a valid output resolution.")
    if reels_mode not in ("fit", "crop"):
        raise ProcessingError("Choose a valid vertical video fit mode.")
    if bitrate_kbps is not None and not 250 <= bitrate_kbps <= 20000:
        raise ProcessingError("Bitrate must be between 250 and 20,000 kbps.")

    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    command = [
        ffmpeg_binary,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "0:a?",
        "-c:v",
        "libx264",
        "-preset",
        QUALITY_PRESETS[quality]["preset"],
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]
    video_filter = build_video_filter(
        metadata.width,
        metadata.height,
        resolution=resolution,
        reels=reels,
        reels_mode=reels_mode,
        allow_upscale=allow_upscale,
    )
    if video_filter:
        command.extend(["-vf", video_filter])
    if bitrate_kbps is None:
        command.extend(["-crf", QUALITY_PRESETS[quality]["crf"]])
    else:
        command.extend(
            [
                "-b:v",
                f"{bitrate_kbps}k",
                "-maxrate",
                f"{bitrate_kbps}k",
                "-bufsize",
                f"{bitrate_kbps * 2}k",
            ]
        )
    if metadata.has_audio:
        command.extend(["-c:a", "aac", "-b:a", "128k"])
    else:
        command.append("-an")

    temporary = tempfile.NamedTemporaryFile(
        prefix=f".{destination.stem}_", suffix=".mp4", dir=destination.parent, delete=False
    )
    temporary_path = Path(temporary.name)
    temporary.close()
    command.extend(["-f", "mp4", str(temporary_path)])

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
            raise ProcessingError(
                "Video processing exceeded the time limit. Try a shorter or smaller video."
            ) from exc
        except OSError as exc:
            raise ProcessingError(
                "The video could not be processed due to a local file error."
            ) from exc

        if result.returncode != 0:
            logger.warning("FFmpeg processing failed: %s", result.stderr[-2000:])
            raise ProcessingError(
                "FFmpeg could not process this video with the selected settings. Try another preset or source file."
            )
        if not temporary_path.is_file() or temporary_path.stat().st_size == 0:
            raise ProcessingError("FFmpeg did not create a valid output video.")
        os.replace(temporary_path, destination)
    finally:
        temporary_path.unlink(missing_ok=True)

    return destination
