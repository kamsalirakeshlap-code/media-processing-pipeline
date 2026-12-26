import json
import subprocess
from types import SimpleNamespace

import pytest

from services.errors import DependencyError, InvalidMediaError
from services.metadata import probe_media


def test_probe_extracts_video_and_audio_metadata(tmp_path, monkeypatch):
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")
    payload = {
        "streams": [
            {"codec_type": "video", "width": 1920, "height": 1080},
            {"codec_type": "audio"},
        ],
        "format": {"duration": "12.5", "format_name": "mov,mp4", "size": "5"},
    }
    monkeypatch.setattr(
        "services.metadata.subprocess.run",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=0, stdout=json.dumps(payload), stderr=""
        ),
    )
    metadata = probe_media(video)
    assert metadata.duration == 12.5
    assert (metadata.width, metadata.height) == (1920, 1080)
    assert metadata.has_audio is True
    assert metadata.file_size == 5


def test_probe_rejects_file_without_video_stream(tmp_path, monkeypatch):
    video = tmp_path / "audio.mp4"
    video.write_bytes(b"audio")
    monkeypatch.setattr(
        "services.metadata.subprocess.run",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=0,
            stdout=json.dumps(
                {"streams": [{"codec_type": "audio"}], "format": {"duration": "1"}}
            ),
            stderr="",
        ),
    )
    with pytest.raises(InvalidMediaError, match="no video stream"):
        probe_media(video)


def test_probe_reports_missing_ffprobe(tmp_path, monkeypatch):
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")

    def missing(*_args, **_kwargs):
        raise FileNotFoundError

    monkeypatch.setattr("services.metadata.subprocess.run", missing)
    with pytest.raises(DependencyError, match="FFprobe is not installed"):
        probe_media(video)


def test_probe_reports_timeout(tmp_path, monkeypatch):
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video")

    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("ffprobe", 1)

    monkeypatch.setattr("services.metadata.subprocess.run", timeout)
    from services.errors import ProcessingError

    with pytest.raises(ProcessingError, match="inspection timed out"):
        probe_media(video, timeout=1)
