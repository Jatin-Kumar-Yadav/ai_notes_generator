"""Local HTTP interface for the lecture-processing pipeline."""

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect

from src.pipeline.orchestrator import JOBS_DIR, PROJECT_ROOT, VIDEO_EXTENSIONS, run_pipeline
from src.notes.markdown import normalize_display_math


MAX_UPLOAD_BYTES = 1024 ** 3
FRONTEND = PROJECT_ROOT / "frontend" / "dist"
executor = ThreadPoolExecutor(max_workers=1)
state_lock = Lock()
active_jobs = set()
logger = logging.getLogger(__name__)

app = FastAPI(title="Lecture Notes")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


def save_job(workspace, **job):
    temporary = workspace / "job.tmp"
    with state_lock:
        temporary.write_text(json.dumps(job), encoding="utf-8")
        temporary.replace(workspace / "job.json")


def process_job(workspace, video, job):
    def report(stage):
        job.update(status="running", stage=stage)
        save_job(workspace, **job)

    try:
        run_pipeline(video, workspace=workspace, on_stage=report)
        job.update(status="complete", stage="Notes ready")
    except Exception:
        logger.exception("Lecture processing failed for job %s", job["id"])
        job.update(status="failed", message=f'{job["stage"]} failed. See the local server log.')
    finally:
        try:
            save_job(workspace, **job)
        finally:
            with state_lock:
                active_jobs.discard(job["id"])


def read_job(job_id):
    workspace = JOBS_DIR / job_id.hex
    with state_lock:
        try:
            job = json.loads((workspace / "job.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise HTTPException(404, "Lecture not found.") from None
        if job["status"] in {"queued", "running"} and job["id"] not in active_jobs:
            job.update(status="failed", message="Processing was interrupted. Upload the video again.")
    return workspace, job


@app.post("/api/jobs", status_code=202)
async def create_job(request: Request, filename: str):
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Send the lecture video as a binary upload.")
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    extension = Path(name).suffix.lower()
    if extension not in VIDEO_EXTENSIONS:
        raise HTTPException(415, "Choose an MP4, MKV, AVI, or MOV video.")
    length = request.headers.get("content-length")
    if length is not None and (not length.isdecimal() or int(length) > MAX_UPLOAD_BYTES):
        raise HTTPException(413, "The upload limit is 1 GB.")

    job_id = uuid4()
    workspace = JOBS_DIR / job_id.hex
    input_dir = workspace / "data" / "videos"
    input_dir.mkdir(parents=True)
    video = input_dir / f"lecture{extension}"
    size = 0
    try:
        with video.open("wb") as stream:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "The upload limit is 1 GB.")
                stream.write(chunk)
        if not size:
            raise HTTPException(400, "The video file is empty.")
    except (HTTPException, ClientDisconnect, OSError) as error:
        video.unlink(missing_ok=True)
        if isinstance(error, ClientDisconnect):
            raise HTTPException(400, "The upload was interrupted.") from None
        raise

    job = {
        "id": job_id.hex,
        "filename": name[:255],
        "status": "queued",
        "stage": "Waiting to process",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    save_job(workspace, **job)
    with state_lock:
        active_jobs.add(job_id.hex)
    executor.submit(process_job, workspace, video, job.copy())
    return job


@app.get("/api/jobs/{job_id}")
def get_job(job_id: UUID):
    return read_job(job_id)[1]


@app.get("/api/jobs/{job_id}/notes")
def get_notes(job_id: UUID, download: bool = False):
    workspace, job = read_job(job_id)
    notes = workspace / "outputs" / "final_notes" / "lecture.md"
    if job["status"] != "complete" or not notes.is_file():
        raise HTTPException(404, "Notes are not available yet.")
    headers = {"Content-Disposition": 'attachment; filename="lecture-notes.md"'} if download else None
    return Response(
        normalize_display_math(notes.read_text(encoding="utf-8")),
        media_type="text/markdown",
        headers=headers,
    )


@app.get("/api/jobs/{job_id}/frames/{filename}")
def get_frame(job_id: UUID, filename: str):
    workspace, job = read_job(job_id)
    if job["status"] != "complete" or not re.fullmatch(r"keyframe_\d+_\d+(?:\.\d+)?s\.jpg", filename):
        raise HTTPException(404, "Screenshot not found.")
    image = workspace / "outputs" / "detected_keyframes" / "lecture" / filename
    if not image.is_file():
        raise HTTPException(404, "Screenshot not found.")
    return FileResponse(image, media_type="image/jpeg")


if FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
