# Media Processing Pipeline

A beginner-friendly Flask application for uploading videos, validating media with FFprobe, transcoding to H.264 MP4, making a JPEG thumbnail, and preparing a 9:16 reel. It is designed as an educational UpToSkills internship project and local demonstration.

> **Educational use only:** this project is not hardened for an internet-facing production media service. For public deployment, add authentication, persistent job storage, malware/content scanning, rate limits, storage quotas, worker isolation, and an appropriate media-processing sandbox.

## Features

- Upload MP4, MOV, AVI, MKV, and WebM files, subject to the capabilities of the installed FFmpeg build.
- Validate extensions, upload size, and actual video metadata (including a video stream and valid duration) before processing.
- Transcode to MP4 with H.264 video and AAC audio when an audio stream is present. Silent videos stay silent.
- Choose High, Balanced, or Small File quality; optionally set a video bitrate from 250 to 20,000 kbps.
- Select Original, 1080p, 720p, or 480p output resolution for web video. Resolution caps do not upscale by default.
- Create vertical 9:16 output with full-frame padding or center crop. The 1080 × 1920 canvas is the target; source frames are not enlarged unless explicitly enabled.
- Generate a JPEG thumbnail automatically or enter a timestamp in seconds.
- Compare source and output sizes, including when processing produces a larger file.
- Download only files attached to a job in the current browser session.
- Retain a session-scoped history while the Flask application process is running. Uploaded originals and incomplete outputs are cleaned up after a job.

Processing is **synchronous**: the request stays open until the job succeeds or fails. The UI shows an indeterminate loading state, not fabricated percentage progress. Job records are held in memory and are lost when the app restarts. A job's result is never shown as completed until transcoding, output inspection, and thumbnail generation have all succeeded.

## Architecture

```text
Browser
  └─ Flask routes (app.py)
      ├─ Upload validation and session-scoped job registry
      ├─ FFprobe inspection (services/metadata.py)
      ├─ H.264 MP4 transcoding (services/transcoder.py)
      ├─ Resolution/reel filters (services/optimizer.py)
      └─ FFmpeg frame extraction + Pillow JPEG normalization (services/thumbnail.py)
```

### Folder structure

```text
media-processing-pipeline/
├── app.py
├── config.py
├── requirements.txt
├── README.md
├── services/
│   ├── errors.py
│   ├── metadata.py
│   ├── optimizer.py
│   ├── thumbnail.py
│   └── transcoder.py
├── templates/
│   ├── index.html
│   └── results.html
├── static/
│   ├── css/style.css
│   └── js/app.js
├── tests/
├── uploads/
├── outputs/
└── thumbnails/
```

Storage directories are configurable and ignored by Git except for their `.gitkeep` markers. All stored filenames are generated job IDs; original client filenames are never used as filesystem paths.

## Prerequisites

- Python 3.11 or newer.
- FFmpeg **including FFprobe**. Both programs must be discoverable on `PATH`, or configured with `FFMPEG_BINARY` and `FFPROBE_BINARY`.
- A Windows PowerShell terminal (commands below are also straightforward to adapt for other operating systems).

### Install FFmpeg on Windows

One convenient option is `winget`:

```powershell
winget install --id Gyan.FFmpeg.Shared --exact
```

If `winget` is unavailable, download a current Windows FFmpeg build from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), extract it, and add its `bin` directory to your user or system `PATH`. Close and reopen PowerShell after changing `PATH`.

Confirm both commands are available:

```powershell
ffmpeg -version
ffprobe -version
```

The app reports a helpful error if either executable is missing. The automated tests mock the external programs and do not need FFmpeg; the manual transcoding tests do.

## Setup and run (Windows PowerShell)

Run these commands from the project directory:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

If PowerShell blocks virtual-environment activation, either allow it for the current user according to your organization's policy or invoke the venv Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open **http://127.0.0.1:5000**. The built-in Flask server is for local development, not production deployment. For local debugging only, set `$env:FLASK_DEBUG = "1"` before launching.

### Optional configuration

Configuration is read from environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `MEDIA_UPLOAD_DIR` | `uploads` in project folder | Temporary originals |
| `MEDIA_OUTPUT_DIR` | `outputs` in project folder | Processed MP4 files |
| `MEDIA_THUMBNAIL_DIR` | `thumbnails` in project folder | Generated JPEG files |
| `MAX_UPLOAD_BYTES` | 524,288,000 (500 MiB) | Per-file upload maximum |
| `FFMPEG_BINARY` | `ffmpeg` | FFmpeg executable or full path |
| `FFPROBE_BINARY` | `ffprobe` | FFprobe executable or full path |
| `PROCESSING_TIMEOUT_SECONDS` | 3600 | Maximum transcode time |
| `PROBE_TIMEOUT_SECONDS` | 30 | Maximum metadata inspection time |
| `FLASK_SECRET_KEY` | Random per application start | Flask session-cookie signing key |

For a deployment where browser sessions must survive application restarts, set a long, random `FLASK_SECRET_KEY` in the process environment; do not commit it.

## How to use

1. Start the app and choose or drop a supported video.
2. Choose **Web video** for a normal MP4, or **Vertical reel** for 9:16.
3. Pick High, Balanced, or Small File quality. Optionally choose a video bitrate; this overrides the quality preset's rate-control value.
4. For web video, choose a maximum resolution or leave Original. Smaller input is not upscaled. For reels, choose full-frame fit with black padding or center crop. Enabling **Allow upscaling** may enlarge source frames.
5. Optionally set the thumbnail timestamp in seconds. It must be non-negative and earlier than the clip duration. With no timestamp, a frame near the start is selected.
6. Start processing and keep the page open. The app reports errors if FFmpeg/FFprobe is missing, the media is invalid, or processing times out.
7. Download the processed video and thumbnail from the results page. The page reports real source/output metadata and file sizes.

### Example output

A successful result includes the job ID, MP4 codec/audio type, clip duration, source and output resolutions, thumbnail timestamp, original and output sizes, and the calculated size change. An output that is larger than its source is explicitly labeled as larger.

## Tests

```powershell
python -m pytest -q
```

Automated tests cover upload validation, session-isolated job and download routes, metadata parsing, missing FFprobe/FFmpeg, audio-less transcoding arguments, and reel dimensions. External process calls are mocked; those tests do **not** verify an actual codec build or file playback.

### Manual end-to-end checks (requires FFmpeg and FFprobe)

1. Upload a valid MP4 with audio; choose Web video, Balanced, Original. Confirm that the MP4 downloads and the page reports the output metadata and thumbnail.
2. Repeat with a video without audio; confirm the result reports “No audio” and plays without an audio stream.
3. Enter a timestamp inside the clip, then verify the downloaded JPEG depicts the selected moment. Try a timestamp at or past the end and confirm it is rejected.
4. Choose Vertical reel, Fit full frame with padding. Inspect the 1080 × 1920 output and verify that the whole source image is visible without distortion.
5. Choose Crop to fill and compare the center-cropped result. Try a smaller source with Allow upscaling unchecked, then checked.
6. Compare the displayed input/output sizes. A larger output should be reported as larger rather than presented as a reduction.
7. Temporarily make FFmpeg unavailable (for example, use an invalid `FFMPEG_BINARY`) and submit a valid file. The job should fail with an actionable dependency message and no downloadable output.

## Common issues

- **FFmpeg or FFprobe not installed:** install a Windows build and restart the terminal/application. Check `ffmpeg -version` and `ffprobe -version`.
- **Unsupported/corrupt video:** verify it plays locally and that your FFmpeg build supports its codecs. Renaming an extension does not make file contents valid.
- **Processing timeout:** try a shorter or lower-resolution source, or adjust `PROCESSING_TIMEOUT_SECONDS` for a trusted local workload.
- **Upload too large:** use a smaller video or increase `MAX_UPLOAD_BYTES` carefully; ensure available disk space is sufficient.
- **No thumbnail at selected time:** use a timestamp earlier in the clip. Very short or damaged videos may not have an extractable frame.
- **Cookie/session issue after restart:** in-memory jobs are intentionally temporary and unavailable after restart. A random default cookie key also changes each restart; set `FLASK_SECRET_KEY` if a stable local session cookie is useful.

## Limitations and future work

- Synchronous processing blocks one Flask request per video and has no reliable live percent-complete reporting.
- Job metadata is in process memory; history is not persistent and does not work across multiple app workers.
- The upload is validated by FFprobe but is not malware-scanned. Do not expose this educational app as a public upload service.
- Future improvements could add a persistent job database, a bounded worker queue, cancellation and FFmpeg progress reporting, authentication, resource quotas, and production deployment hardening.
