from types import SimpleNamespace

import pytest

from services.errors import DependencyError, ProcessingError
from services.metadata import MediaMetadata
from services.optimizer import build_video_filter
from services.transcoder import transcode_video


def test_index_renders_upload_interface(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"New processing job" in response.data
    assert b"Vertical reel" in response.data


def test_missing_job_file_returns_not_found(client):
    job_id = "c" * 32
    with client.session_transaction() as session:
        session["job_ids"] = [job_id]
    client.application.extensions["media_jobs"][job_id] = {
        "id": job_id,
        "status": "completed",
    }
    assert client.get(f"/jobs/{job_id}/download/video").status_code == 404


def test_missing_ffmpeg_is_reported(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    metadata = MediaMetadata(2.0, 640, 480, False, "mp4", source.stat().st_size)

    def missing(*_args, **_kwargs):
        raise FileNotFoundError

    monkeypatch.setattr("services.transcoder.subprocess.run", missing)
    with pytest.raises(DependencyError, match="FFmpeg is not installed"):
        transcode_video(source, tmp_path / "output.mp4", metadata)
    assert list(tmp_path.glob(".*.mp4")) == []


def test_transcoder_maps_audio_only_when_present(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    captured = {}

    def fake_run(command, **_kwargs):
        captured["command"] = command
        from pathlib import Path

        Path(command[-1]).write_bytes(b"output")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr("services.transcoder.subprocess.run", fake_run)
    metadata = MediaMetadata(2.0, 640, 480, False, "mp4", source.stat().st_size)
    output = transcode_video(source, tmp_path / "output.mp4", metadata)
    assert output.read_bytes() == b"output"
    assert "-an" in captured["command"]
    assert "-c:a" not in captured["command"]


def test_reel_fit_does_not_upscale_source():
    video_filter = build_video_filter(720, 1280, reels=True, reels_mode="fit")
    assert video_filter.startswith(
        "scale=720:1280:force_original_aspect_ratio=decrease:force_divisible_by=2,"
    )
    assert "pad=1080:1920" in video_filter


def test_reel_crop_dimensions_avoid_upscaling_by_default():
    video_filter = build_video_filter(1920, 1080, reels=True, reels_mode="crop")
    assert "scale=594:1056:force_original_aspect_ratio=increase" in video_filter
    assert "crop=594:1056" in video_filter


def test_tiny_reel_crop_requires_explicit_upscaling():
    with pytest.raises(ProcessingError, match="too small for a vertical crop"):
        build_video_filter(8, 8, reels=True, reels_mode="crop")
