import logging
import math
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path

from flask import (
    Flask,
    abort,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from werkzeug.exceptions import RequestEntityTooLarge

from config import Config
from services.errors import (
    DependencyError,
    InvalidMediaError,
    ProcessingError,
    UploadTooLargeError,
)
from services.metadata import probe_media
from services.optimizer import QUALITY_PRESETS, RESOLUTION_HEIGHTS
from services.thumbnail import generate_thumbnail
from services.transcoder import transcode_video


ALLOWED_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
HISTORY_LIMIT = 20
BITRATE_MIN = 250
BITRATE_MAX = 20000

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _store_upload(upload, destination, max_bytes):
    size = 0
    try:
        with destination.open("xb") as output:
            while True:
                chunk = upload.stream.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise UploadTooLargeError(
                        f"Videos must be no larger than {_format_upload_limit(max_bytes)}."
                    )
                output.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    if size == 0:
        destination.unlink(missing_ok=True)
        raise InvalidMediaError("The selected video file is empty.")
    return size


def _format_upload_limit(limit):
    megabyte = 1024 * 1024
    if limit < megabyte:
        return f"{limit:,} bytes"
    return f"{(limit + megabyte - 1) // megabyte} MB"


def _job_for_session(job_id):
    if job_id not in session.get("job_ids", []):
        abort(404)
    with current_app.extensions["media_jobs_lock"]:
        job = current_app.extensions["media_jobs"].get(job_id)
    if job is None:
        abort(404)
    return job


def _remember_job(job_id):
    job_ids = session.get("job_ids", [])
    session["job_ids"] = ([job_id] + [item for item in job_ids if item != job_id])[
        :HISTORY_LIMIT
    ]


def _form_options():
    mode = request.form.get("mode", "standard")
    quality = request.form.get("quality", "balanced")
    resolution = request.form.get("resolution", "original")
    reels_mode = request.form.get("reels_mode", "fit")
    allow_upscale = request.form.get("allow_upscale") == "on"

    if mode not in ("standard", "reels"):
        raise ProcessingError("Choose a valid processing mode.")
    if quality not in QUALITY_PRESETS:
        raise ProcessingError("Choose a valid quality preset.")
    if resolution not in ("original", *RESOLUTION_HEIGHTS.keys()):
        raise ProcessingError("Choose a valid output resolution.")
    if reels_mode not in ("fit", "crop"):
        raise ProcessingError("Choose a valid vertical video fit mode.")

    bitrate_text = request.form.get("bitrate_kbps", "").strip()
    bitrate = None
    if bitrate_text:
        try:
            bitrate = int(bitrate_text)
        except ValueError as exc:
            raise ProcessingError("Enter the video bitrate as a whole number of kbps.") from exc
        if not BITRATE_MIN <= bitrate <= BITRATE_MAX:
            raise ProcessingError(
                f"Bitrate must be between {BITRATE_MIN} and {BITRATE_MAX} kbps."
            )

    timestamp_text = request.form.get("thumbnail_timestamp", "").strip()
    timestamp = None
    if timestamp_text:
        try:
            timestamp = float(timestamp_text)
        except ValueError as exc:
            raise ProcessingError("Thumbnail timestamp must be a number of seconds.") from exc
        if not math.isfinite(timestamp) or timestamp < 0:
            raise ProcessingError("Thumbnail timestamp must be zero or greater.")

    return {
        "mode": mode,
        "quality": quality,
        "resolution": resolution,
        "reels_mode": reels_mode,
        "allow_upscale": allow_upscale,
        "bitrate_kbps": bitrate,
        "thumbnail_timestamp": timestamp,
    }


def _save_job(job_id, job):
    with current_app.extensions["media_jobs_lock"]:
        current_app.extensions["media_jobs"][job_id] = job


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    @app.context_processor
    def template_config():
        return {"max_upload_label": _format_upload_limit(app.config["MAX_UPLOAD_BYTES"])}

    for directory_key in ("UPLOAD_DIR", "OUTPUT_DIR", "THUMBNAIL_DIR"):
        Path(app.config[directory_key]).mkdir(parents=True, exist_ok=True)
    app.extensions["media_jobs"] = {}
    app.extensions["media_jobs_lock"] = threading.RLock()

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(_error):
        return render_template(
            "index.html",
            error=f"Upload is too large. The configured maximum video size is {_format_upload_limit(app.config['MAX_UPLOAD_BYTES'])}.",
            history=_history(),
        ), 413

    def _history():
        jobs = app.extensions["media_jobs"]
        with app.extensions["media_jobs_lock"]:
            return [
                jobs[job_id]
                for job_id in session.get("job_ids", [])
                if job_id in jobs
            ]

    @app.get("/")
    def index():
        return render_template("index.html", history=_history(), error=None)

    @app.post("/process")
    def process():
        upload = request.files.get("video")
        if upload is None or not upload.filename:
            return render_template(
                "index.html",
                history=_history(),
                error="Choose a video file before starting the pipeline.",
            ), 400

        extension = Path(upload.filename).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            return render_template(
                "index.html",
                history=_history(),
                error="Unsupported file extension. Choose MP4, MOV, AVI, MKV, or WebM.",
            ), 400

        try:
            options = _form_options()
        except ProcessingError as exc:
            return render_template("index.html", history=_history(), error=str(exc)), 400

        job_id = uuid.uuid4().hex
        upload_path = Path(app.config["UPLOAD_DIR"]) / f"{job_id}{extension}"
        output_path = Path(app.config["OUTPUT_DIR"]) / f"{job_id}.mp4"
        thumbnail_path = Path(app.config["THUMBNAIL_DIR"]) / f"{job_id}.jpg"
        job = {
            "id": job_id,
            "status": "processing",
            "created_at": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"),
            "options": options,
        }
        _save_job(job_id, job)
        _remember_job(job_id)

        try:
            _store_upload(upload, upload_path, app.config["MAX_UPLOAD_BYTES"])
            metadata = probe_media(
                upload_path,
                ffprobe_binary=app.config["FFPROBE_BINARY"],
                timeout=app.config["PROBE_TIMEOUT_SECONDS"],
            )
            timestamp = options["thumbnail_timestamp"]
            if timestamp is None:
                timestamp = min(1.0, metadata.duration / 2)
            elif timestamp >= metadata.duration:
                raise ProcessingError(
                    "Thumbnail timestamp must be earlier than the video duration."
                )

            transcode_video(
                upload_path,
                output_path,
                metadata,
                quality=options["quality"],
                resolution=options["resolution"],
                bitrate_kbps=options["bitrate_kbps"],
                reels=options["mode"] == "reels",
                reels_mode=options["reels_mode"],
                allow_upscale=options["allow_upscale"],
                ffmpeg_binary=app.config["FFMPEG_BINARY"],
                timeout=app.config["PROCESSING_TIMEOUT_SECONDS"],
            )
            output_metadata = probe_media(
                output_path,
                ffprobe_binary=app.config["FFPROBE_BINARY"],
                timeout=app.config["PROBE_TIMEOUT_SECONDS"],
            )
            generate_thumbnail(
                upload_path,
                thumbnail_path,
                timestamp,
                ffmpeg_binary=app.config["FFMPEG_BINARY"],
                timeout=min(app.config["PROCESSING_TIMEOUT_SECONDS"], 300),
            )

            output_size = output_path.stat().st_size
            job.update(
                {
                    "status": "completed",
                    "metadata": metadata.to_dict(),
                    "output_metadata": output_metadata.to_dict(),
                    "output_size": output_size,
                    "size_reduction_percent": round(
                        (metadata.file_size - output_size) / metadata.file_size * 100, 1
                    ),
                    "timestamp": timestamp,
                    "error": None,
                }
            )
            _save_job(job_id, job)
            return redirect(url_for("results", job_id=job_id), code=303)
        except UploadTooLargeError as exc:
            job.update({"status": "failed", "error": str(exc)})
            _save_job(job_id, job)
            upload_path.unlink(missing_ok=True)
            return render_template("results.html", job=job, error=job["error"]), 413
        except (ProcessingError, OSError) as exc:
            user_message = (
                str(exc)
                if isinstance(exc, ProcessingError)
                else "A local storage error interrupted the media pipeline."
            )
            logger.info("Media job %s failed: %s", job_id, user_message)
            job.update({"status": "failed", "error": user_message})
            _save_job(job_id, job)
            upload_path.unlink(missing_ok=True)
            output_path.unlink(missing_ok=True)
            thumbnail_path.unlink(missing_ok=True)
            status_code = 503 if isinstance(exc, DependencyError) else 422
            return render_template("results.html", job=job, error=user_message), status_code
        finally:
            if upload_path.exists() and job.get("status") == "completed":
                upload_path.unlink(missing_ok=True)

    @app.get("/jobs/<job_id>")
    def results(job_id):
        job = _job_for_session(job_id)
        return render_template("results.html", job=job, error=job.get("error"))

    @app.get("/jobs/<job_id>/status")
    def job_status(job_id):
        job = _job_for_session(job_id)
        return jsonify({"id": job["id"], "status": job["status"], "error": job.get("error")})

    @app.get("/jobs/<job_id>/download/<kind>")
    def download(job_id, kind):
        job = _job_for_session(job_id)
        if job["status"] != "completed":
            abort(404)
        if kind == "video":
            path = Path(app.config["OUTPUT_DIR"]) / f"{job_id}.mp4"
            filename = f"processed-{job_id[:8]}.mp4"
            mimetype = "video/mp4"
        elif kind == "thumbnail":
            path = Path(app.config["THUMBNAIL_DIR"]) / f"{job_id}.jpg"
            filename = f"thumbnail-{job_id[:8]}.jpg"
            mimetype = "image/jpeg"
        else:
            abort(404)
        if not path.is_file():
            abort(404)
        return send_file(
            path,
            mimetype=mimetype,
            as_attachment=True,
            download_name=filename,
            conditional=True,
        )

    @app.get("/jobs/<job_id>/thumbnail")
    def thumbnail_preview(job_id):
        job = _job_for_session(job_id)
        if job["status"] != "completed":
            abort(404)
        path = Path(app.config["THUMBNAIL_DIR"]) / f"{job_id}.jpg"
        if not path.is_file():
            abort(404)
        return send_file(path, mimetype="image/jpeg", conditional=True)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
