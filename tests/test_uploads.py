import io

from services.metadata import MediaMetadata


def _metadata(file_size=4):
    return MediaMetadata(
        duration=4.0,
        width=1280,
        height=720,
        has_audio=True,
        format_name="mov,mp4,m4a,3gp,3g2,mj2",
        file_size=file_size,
    )


def test_rejects_unsupported_extension(client):
    response = client.post(
        "/process",
        data={"video": (io.BytesIO(b"not a video"), "document.txt")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert b"Unsupported file extension" in response.data


def test_rejects_file_over_configured_limit(client):
    response = client.post(
        "/process",
        data={"video": (io.BytesIO(b"x" * 33), "large.mp4")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 413
    assert b"no larger than 32 bytes" in response.data


def test_requires_a_video_file(client):
    response = client.post("/process", data={}, content_type="multipart/form-data")
    assert response.status_code == 400
    assert b"Choose a video file" in response.data


def test_invalid_media_is_reported_without_running_transcode(client, monkeypatch):
    def reject_media(*_args, **_kwargs):
        from services.errors import InvalidMediaError

        raise InvalidMediaError("This file is not a valid video.")

    monkeypatch.setattr("app.probe_media", reject_media)
    response = client.post(
        "/process",
        data={"video": (io.BytesIO(b"fake"), "clip.mp4")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 422
    assert b"This file is not a valid video." in response.data


def test_missing_ffprobe_is_reported_as_dependency_error(client, monkeypatch):
    from services.errors import DependencyError

    def missing_probe(*_args, **_kwargs):
        raise DependencyError("FFprobe is not installed.")

    monkeypatch.setattr("app.probe_media", missing_probe)
    response = client.post(
        "/process",
        data={"video": (io.BytesIO(b"video"), "clip.mp4")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 503
    assert b"FFprobe is not installed." in response.data


def test_completed_upload_can_be_downloaded(client, monkeypatch):
    probe_results = iter((_metadata(4), _metadata(3)))

    monkeypatch.setattr("app.probe_media", lambda *_args, **_kwargs: next(probe_results))

    def write_video(_source, destination, *_args, **_kwargs):
        destination.write_bytes(b"out")
        return destination

    def write_thumbnail(_source, destination, *_args, **_kwargs):
        destination.write_bytes(b"jpeg")
        return destination

    monkeypatch.setattr("app.transcode_video", write_video)
    monkeypatch.setattr("app.generate_thumbnail", write_thumbnail)

    response = client.post(
        "/process",
        data={"video": (io.BytesIO(b"data"), "clip.mp4")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"PIPELINE COMPLETE" in response.data
    assert b"25.0% smaller" in response.data
    with client.session_transaction() as session:
        job_id = session["job_ids"][0]

    video = client.get(f"/jobs/{job_id}/download/video")
    thumbnail = client.get(f"/jobs/{job_id}/download/thumbnail")
    preview = client.get(f"/jobs/{job_id}/thumbnail")
    assert video.status_code == 200
    assert video.data == b"out"
    assert thumbnail.status_code == 200
    assert thumbnail.data == b"jpeg"
    assert preview.status_code == 200
    assert preview.headers["Content-Disposition"].startswith("inline")


def test_reports_when_transcoding_makes_video_larger(client, monkeypatch):
    probe_results = iter((_metadata(4), _metadata(10)))
    monkeypatch.setattr("app.probe_media", lambda *_args, **_kwargs: next(probe_results))

    def write_larger_video(_source, destination, *_args, **_kwargs):
        destination.write_bytes(b"larger-out")
        return destination

    def write_thumbnail(_source, destination, *_args, **_kwargs):
        destination.write_bytes(b"jpeg")
        return destination

    monkeypatch.setattr("app.transcode_video", write_larger_video)
    monkeypatch.setattr("app.generate_thumbnail", write_thumbnail)
    response = client.post(
        "/process",
        data={"video": (io.BytesIO(b"data"), "clip.mp4")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"150.0% larger" in response.data


def test_unrecognized_job_cannot_be_viewed_or_downloaded(client):
    assert client.get("/jobs/" + "a" * 32).status_code == 404
    assert client.get("/jobs/" + "a" * 32 + "/download/video").status_code == 404


def test_processing_status_does_not_expose_another_sessions_job(client, app):
    job_id = "b" * 32
    app.extensions["media_jobs"][job_id] = {"id": job_id, "status": "completed", "error": None}
    assert client.get(f"/jobs/{job_id}/status").status_code == 404
