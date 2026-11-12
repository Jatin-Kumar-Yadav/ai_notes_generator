"""Local HTTP interface for the lecture-processing pipeline."""

import json
import hashlib
import logging
import os
import re
import subprocess
import sys
from tempfile import SpooledTemporaryFile, TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from sqlite3 import IntegrityError
from itertools import islice
from statistics import median
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4
from zipfile import ZipFile

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect
from starlette.background import BackgroundTask

from src.pipeline.orchestrator import JOBS_DIR, PROJECT_ROOT, VIDEO_EXTENSIONS, run_pipeline
from src.notes.markdown import normalize_display_math
from src.notes.flashcards import extract_flashcards
from backend.library import library, read_note
from backend.gemini_settings import gemini_key, save_gemini_key
from backend.youtube import download_video, video_id
from backend.study_chat import collect_formulas, generate_answer, note_passages, retrieve
from backend.quiz import across_lectures, excerpt_questions, generate_candidates, numerical_answer, select_questions, validate_pool
from backend.revision import build_graph, extract_topics, revision_path, topic_key
from backend.audio_lesson import synthesize, write_script
from backend.library_search import search_lectures


MAX_UPLOAD_BYTES = 1024 ** 3
SAMPLE_NAME = re.compile(r"sample_\d+_(\d+(?:\.\d+)?)s\.jpg")
CROP_NAME = re.compile(r"(keyframe_\d+_\d+(?:\.\d+)?s)_line_\d+\.jpg")
FRONTEND = PROJECT_ROOT / "frontend" / "dist"
executor = ThreadPoolExecutor(max_workers=1)
state_lock = Lock()
active_jobs = set()
audio_lock = Lock()
logger = logging.getLogger(__name__)
VIDEO_STAGES = (
    "Extracting audio", "Transcribing speech", "Sampling video frames", "Detecting keyframes",
    "Detecting math regions", "Recognizing equations", "Aligning speech and visuals",
    "Generating notes", "Formatting notes",
)

app = FastAPI(title="Lecture Notes")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.get("/api/health")
def health():
    instance = hashlib.sha256(os.path.normcase(str(PROJECT_ROOT)).encode()).hexdigest()
    return {"app": "NoteSense", "instance": instance}


@app.get("/api/settings/gemini")
def gemini_status():
    return {"configured": bool(gemini_key(PROJECT_ROOT))}


@app.put("/api/settings/gemini")
async def update_gemini_key(request: Request):
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415, "Send the Gemini key as JSON.")
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(422, "Enter a Gemini API key.") from None
    key = body.get("api_key") if isinstance(body, dict) else None
    key = key.strip() if isinstance(key, str) else ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", key):
        raise HTTPException(422, "Enter a Gemini API key without spaces or quotes.")
    try:
        save_gemini_key(PROJECT_ROOT, key)
    except OSError:
        raise HTTPException(500, "Could not write the local .env file. Check project folder permissions.") from None
    return {"configured": True}


def save_job(workspace, **job):
    temporary = workspace / "job.tmp"
    with state_lock:
        temporary.write_text(json.dumps(job), encoding="utf-8")
        temporary.replace(workspace / "job.json")


def process_job(workspace, video, job, transcript=None):
    timeline = []
    job["timeline"] = timeline
    started = None
    job_start = monotonic()
    historical_durations = {}

    def finish_stage(status):
        if started is not None:
            current = timeline[-1]
            duration = round(monotonic() - started, 2)
            current.update(status=status, duration_seconds=duration)
            counts = frame_counts(workspace)
            if counts:
                current["workload"] = counts
            if status == "complete" and "predicted_seconds" in current:
                current["prediction_error_seconds"] = round(duration - current["predicted_seconds"], 2)

    def report(stage):
        nonlocal started
        finish_stage("complete")
        try:
            (workspace / "frame-progress.json").unlink(missing_ok=True)
        except PermissionError:
            logger.debug("The viewer is reading frame progress")
        started = monotonic()
        timeline.append({"stage": stage, "status": "running",
                         "started_at": datetime.now(timezone.utc).isoformat()})
        if stage in historical_durations:
            timeline[-1]["predicted_seconds"] = median(historical_durations[stage])
        job.update(status="running", stage=stage)
        save_job(workspace, **job)

    def warn(message):
        if timeline:
            timeline[-1].setdefault("warnings", []).append(message)
            save_job(workspace, **job)

    try:
        historical_durations = stage_durations(job.get("source_mode"))
        if job.get("source_mode") == "youtube_video":
            report("Downloading YouTube video")
            job["filename"] = download_video(job["source_url"], video, MAX_UPLOAD_BYTES)[:255]
        if transcript is None:
            job["input_bytes"] = video.stat().st_size
            run_pipeline(video, workspace=workspace, on_stage=report, on_warning=warn)
        else:
            job["transcript_characters"] = len(transcript)
            outputs = workspace / "outputs"
            fusion = outputs / "fusion"
            fusion.mkdir(parents=True, exist_ok=True)
            (fusion / "lecture.json").write_text("[]", encoding="utf-8")
            for stage, script in (
                ("Generating notes from transcript", "generate_notes.py"),
                ("Formatting notes", "format_notes.py"),
            ):
                report(stage)
                subprocess.run(
                    [sys.executable, str(PROJECT_ROOT / "src" / "notes" / script)],
                    cwd=workspace, check=True,
                    env={**os.environ, "LECTURE_WORKSPACE": str(workspace)},
                )
            if not (outputs / "final_notes" / "lecture.md").is_file():
                raise RuntimeError("The transcript run did not produce notes.")
        finish_stage("complete")
        job.update(status="complete", stage="Notes ready", completed_at=datetime.now(timezone.utc).isoformat())
    except Exception:
        finish_stage("failed")
        logger.exception("Lecture processing failed for job %s", job["id"])
        message = f'{job["stage"]} failed. See the local server log.'
        if job["stage"] == "Downloading YouTube video":
            message = "Could not retrieve the video. Check access and the local downloader, upload a copy, or supply a transcript."
        job.update(status="failed", message=message)
    finally:
        try:
            job["processing_seconds"] = round(monotonic() - job_start, 2)
            errors = [abs(step["prediction_error_seconds"]) for step in timeline if "prediction_error_seconds" in step]
            if errors:
                job["eta_mean_absolute_error_seconds"] = round(sum(errors) / len(errors), 2)
            if job.get("source_mode") == "youtube_video":
                audio = workspace / "outputs" / "audio" / "lecture.wav"
                for media in [*video.parent.glob("lecture.*"), audio]:
                    try:
                        media.unlink(missing_ok=True)
                    except OSError:
                        logger.warning("Could not remove temporary media for job %s", job["id"])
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
        except (json.JSONDecodeError, UnicodeError):
            raise HTTPException(500, "The saved lecture record could not be read.") from None
        if not isinstance(job, dict) or "status" not in job:
            raise HTTPException(500, "The saved lecture record is incomplete.")
        if job["status"] in {"queued", "running"} and job_id.hex not in active_jobs:
            job.update(status="failed", message="Processing was interrupted.")
            timeline = job.get("timeline", [])
            if timeline and timeline[-1]["status"] == "running":
                timeline[-1]["status"] = "interrupted"
    return workspace, job


@app.post("/api/jobs", status_code=202)
async def create_job(request: Request, filename: str, subject_id: int | None = None):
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
    return queue_job(workspace, video, job, subject_id=subject_id)


def queue_job(workspace, video, job, transcript=None, *, subject_id=None):
    if transcript is not None:
        directory = workspace / "outputs" / "transcripts"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "lecture.txt").write_text(transcript, encoding="utf-8")
    if subject_id is not None:
        assign_subject(UUID(job["id"]), SubjectAssignment(subject_id=subject_id), new_job=True)
    with state_lock:
        active_jobs.add(job["id"])
    try:
        save_job(workspace, **job)
        executor.submit(process_job, workspace, video, job.copy(), transcript)
    except Exception:
        with state_lock:
            active_jobs.discard(job["id"])
        raise
    return job


class YouTubeSource(BaseModel):
    url: str = Field(max_length=2048)
    authorized: bool
    transcript: str | None = Field(default=None, max_length=150_000)
    subject_id: int | None = None


@app.post("/api/jobs/youtube", status_code=202)
def create_youtube_job(source: YouTubeSource):
    identifier = video_id(source.url)
    if identifier is None:
        raise HTTPException(422, "Enter a YouTube link to a single video.")
    if not source.authorized:
        raise HTTPException(422, "Confirm that you have permission to process the source.")
    transcript = source.transcript.strip() if source.transcript is not None else None
    if transcript == "":
        raise HTTPException(422, "Enter the lecture transcript.")
    job_id = uuid4().hex
    workspace = JOBS_DIR / job_id
    workspace.mkdir(parents=True)
    job = {
        "id": job_id,
        "filename": f"YouTube lecture {identifier}",
        "source_url": f"https://www.youtube.com/watch?v={identifier}",
        "source_mode": "youtube_transcript" if transcript is not None else "youtube_video",
        "status": "queued",
        "stage": "Waiting to process",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return queue_job(workspace, workspace / "data" / "videos" / "lecture.mp4", job, transcript,
                     subject_id=source.subject_id)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: UUID):
    workspace, job = read_job(job_id)
    with library(JOBS_DIR) as db:
        metadata = db.execute("SELECT subject_id, lecture_date FROM lecture_metadata WHERE job_id = ?",
                              (job_id.hex,)).fetchone()
        if metadata:
            job.update(dict(metadata))
    if job["status"] == "failed":
        job["can_retry"] = retry_source(workspace, job) is not None
    if job["status"] == "running" and job.get("timeline"):
        job["progress"] = processing_progress(job, frame_counts(workspace))
    elif job["status"] == "complete":
        job["progress"] = {"percent": 100}
    return job


def frame_counts(workspace):
    try:
        return json.loads((workspace / "frame-progress.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def stage_durations(mode):
    history = [item for item in list_jobs() if item["status"] == "complete"
               and item.get("source_mode") == mode][:12]
    durations = {}
    for entry in history:
        for step in entry.get("timeline", []):
            if step["status"] == "complete" and step.get("duration_seconds", 0) > 0:
                durations.setdefault(step["stage"], []).append(step["duration_seconds"])
    return durations


def processing_progress(job, counters=None):
    mode = job.get("source_mode")
    stages = VIDEO_STAGES
    if mode == "youtube_transcript":
        stages = ("Generating notes from transcript", "Formatting notes")
    elif mode == "youtube_video":
        stages = ("Downloading YouTube video", *stages)
    current = job["timeline"][-1]
    stage = current["stage"]
    if stage not in stages:
        return {"frames": counters}
    index = stages.index(stage)
    fraction = min(1, counters["completed"] / counters["total"]) if counters else 0
    progress = {"percent": min(99, round(100 * (index + fraction) / len(stages))), "frames": counters}
    durations = stage_durations(mode)
    elapsed = max(0, (datetime.now(timezone.utc) - datetime.fromisoformat(current["started_at"])).total_seconds())
    if all(label in durations for label in stages[index:] if label != "Recognizing equations" or label == stage):
        typical = median(durations[stage])
        predicted = elapsed / fraction if 0 < fraction < 1 else typical
        remaining = max(1, predicted - elapsed)
        remaining += sum(median(durations[label]) for label in stages[index + 1:] if label in durations)
        progress["eta_seconds"] = round(remaining)
    return progress


def original_video(workspace):
    return next((path for path in (workspace / "data" / "videos").glob("lecture.*")
                 if path.is_file() and path.suffix in VIDEO_EXTENSIONS), None)


def retry_source(workspace, job):
    mode = job.get("source_mode")
    if mode == "youtube_video":
        return job.get("source_url")
    if mode == "youtube_transcript":
        path = workspace / "outputs" / "transcripts" / "lecture.txt"
        return path if path.is_file() else None
    seen = {workspace.name}
    while True:
        source = original_video(workspace)
        if source is not None:
            return source
        previous = job.get("retry_of")
        if not isinstance(previous, str) or previous in seen:
            return None
        seen.add(previous)
        try:
            workspace, job = read_job(UUID(previous))
        except (HTTPException, ValueError):
            return None


@app.post("/api/jobs/{job_id}/retry", status_code=202)
def retry_job(job_id: UUID):
    previous_workspace, previous = read_job(job_id)
    if previous["status"] != "failed":
        raise HTTPException(409, "Only failed or interrupted runs can be retried.")
    source = retry_source(previous_workspace, previous)
    if source is None:
        raise HTTPException(404, "The original source is unavailable. Start a new upload or submit the link again.")
    identifier = uuid4().hex
    workspace = JOBS_DIR / identifier
    mode = previous.get("source_mode")
    transcript = source.read_text(encoding="utf-8") if mode == "youtube_transcript" else None
    video = workspace / "data" / "videos" / "lecture.mp4" if mode else source
    workspace.mkdir(parents=True)
    job = {
        "id": identifier,
        "retry_of": job_id.hex,
        "filename": previous["filename"],
        "status": "queued",
        "stage": "Waiting to process",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if mode:
        job.update(source_mode=mode, source_url=previous["source_url"])
    with library(JOBS_DIR) as db:
        metadata = db.execute("SELECT subject_id FROM lecture_metadata WHERE job_id = ?", (job_id.hex,)).fetchone()
    return queue_job(workspace, video, job, transcript, subject_id=metadata["subject_id"] if metadata else None)


@app.get("/api/jobs")
def list_jobs():
    jobs = []
    for manifest in JOBS_DIR.glob("*/job.json"):
        try:
            job_id = UUID(manifest.parent.name)
        except ValueError:
            continue
        try:
            _, job = read_job(job_id)
        except HTTPException:
            logger.warning("Skipping unreadable lecture record %s", job_id.hex)
            continue
        if job.get("id") == job_id.hex and all(
            isinstance(job.get(field), str) for field in ("filename", "created_at")
        ):
            jobs.append(job)
    with library(JOBS_DIR) as db:
        metadata = {
            row["job_id"]: dict(row)
            for row in db.execute("SELECT job_id, subject_id, lecture_date FROM lecture_metadata")
        }
    for job in jobs:
        job.update(metadata.get(job["id"], {}))
        if job["status"] == "complete" and not job.get("completed_at"):
            note = JOBS_DIR / job["id"] / "outputs" / "final_notes" / "lecture.md"
            try:
                job["completed_at"] = datetime.fromtimestamp(note.stat().st_mtime, timezone.utc).isoformat()
            except OSError:
                job["completed_at"] = job["created_at"]
    return sorted(jobs, key=lambda job: job["created_at"], reverse=True)


@app.get("/api/library/search")
def search_library(
    q: str = Query(default="", max_length=300),
    subject_id: int | None = None,
    sort: Literal["relevance", "newest", "lecture_date", "title"] = "relevance",
):
    jobs = [job for job in list_jobs() if subject_id is None or job.get("subject_id") == subject_id]
    return search_lectures(jobs, JOBS_DIR, q, sort)


class SubjectName(BaseModel):
    name: str


class RevisionSelection(BaseModel):
    job_ids: list[str] = Field(min_length=1)


class TopicCompletion(BaseModel):
    complete: bool


@app.get("/api/revision-plans")
def list_revision_plans():
    with library(JOBS_DIR) as db:
        return [json.loads(row["data"]) for row in db.execute("SELECT data FROM revision_plans ORDER BY rowid DESC")]


@app.post("/api/revision-plans", status_code=201)
def create_revision_plan(selection: RevisionSelection):
    ids = set(selection.job_ids)
    jobs = [job for job in scoped_lectures(None, None, None) if job["id"] in ids]
    if len(jobs) != len(ids):
        raise HTTPException(422, "Some selected notes are no longer available.")
    topics = extract_topics(jobs, JOBS_DIR)
    if not topics:
        raise HTTPException(422, "No review topics were found in these notes.")
    subjects = {job.get("subject_id") for job in jobs}
    now = datetime.now(timezone.utc).isoformat()
    plan = {
        "id": uuid4().hex, "job_ids": list(dict.fromkeys(selection.job_ids)), "topics": topics,
        "subject_id": next(iter(subjects)) if len(subjects) == 1 else None,
        "created_at": now, "updated_at": now,
    }
    with library(JOBS_DIR) as db:
        db.execute("INSERT INTO revision_plans VALUES (?, ?)", (plan["id"], json.dumps(plan)))
    return plan


@app.patch("/api/revision-plans/{plan_id}/topics/{topic_id}")
def update_revision_topic(plan_id: UUID, topic_id: str, change: TopicCompletion):
    with library(JOBS_DIR) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT data FROM revision_plans WHERE id = ?", (plan_id.hex,)).fetchone()
        if row is None:
            raise HTTPException(404, "Revision plan not found.")
        plan = json.loads(row["data"])
        topic = next((topic for topic in plan["topics"] if topic["id"] == topic_id), None)
        if topic is None:
            raise HTTPException(404, "Revision topic not found.")
        topic["complete"] = change.complete
        plan["updated_at"] = datetime.now(timezone.utc).isoformat()
        db.execute("UPDATE revision_plans SET data = ? WHERE id = ?", (json.dumps(plan), plan_id.hex))
    return plan


@app.get("/api/knowledge-graph")
def get_knowledge_graph(subject_id: int | None = None):
    jobs = [
        job for job in list_jobs()
        if job["status"] == "complete" and (subject_id is None or job.get("subject_id") == subject_id)
    ]
    with library(JOBS_DIR) as db:
        prerequisites = db.execute("SELECT before_id, after_id FROM topic_prerequisites").fetchall()
        attempts = [
            json.loads(row["result"]) for row in db.execute("SELECT result FROM quiz_attempts")
        ]
    return build_graph(jobs, JOBS_DIR, attempts, prerequisites)


@app.get("/api/dashboard")
def get_dashboard():
    jobs = [job for job in list_jobs() if job["status"] == "complete"]
    with library(JOBS_DIR) as db:
        subjects = db.execute("SELECT COUNT(*) FROM subjects").fetchone()[0]
        attempts = [json.loads(row["result"]) for row in db.execute("SELECT result FROM quiz_attempts")]
        reviews = {
            (row["job_id"], row["card_id"]): datetime.fromisoformat(row["due_at"])
            for row in db.execute("SELECT job_id, card_id, due_at FROM flashcard_reviews")
        }

    graph = build_graph(jobs, JOBS_DIR, attempts, [])
    weak = [
        topic for topic in graph["topics"]
        if topic["assessed"] >= 2 and topic["correct"] * 5 < topic["assessed"] * 4
    ]
    weak.sort(key=lambda topic: (topic["correct"] / topic["assessed"], -topic["assessed"], topic["id"]))
    now = datetime.now(timezone.utc)
    due = []
    recent_audio = []
    for job in jobs:
        outputs = JOBS_DIR / job["id"] / "outputs"
        notes = read_note(JOBS_DIR, job["id"])
        if notes is not None:
            cards = extract_flashcards(normalize_display_math(notes))
            count = sum(reviews.get((job["id"], card["id"]), now) <= now for card in cards)
            if count:
                due.append({"id": job["id"], "filename": job["filename"], "count": count})
        pointer = outputs / "audio_lesson" / "current.json"
        if pointer.is_file():
            recent_audio.append({
                "id": job["id"], "filename": job["filename"],
                "created_at": datetime.fromtimestamp(pointer.stat().st_mtime, timezone.utc).isoformat(),
            })
    total_answers = sum(attempt["total"] for attempt in attempts)
    return {
        "subjects": subjects, "lectures": len(jobs), "topics": len(graph["topics"]),
        "quiz_attempts": len(attempts),
        "quiz_accuracy": sum(attempt["score"] for attempt in attempts) / total_answers if total_answers else None,
        "flashcards_due": sum(item["count"] for item in due),
        "review_queue": due,
        "weak_topics": weak[:5],
        "recent_audio": sorted(recent_audio, key=lambda item: item["created_at"], reverse=True)[:5],
        "timeline": [
            {"id": job["id"], "filename": job["filename"], "lecture_date": job.get("lecture_date")}
            for job in sorted(
                (job for job in jobs if job.get("lecture_date")),
                key=lambda job: job["lecture_date"], reverse=True,
            )[:8]
        ],
    }


class Prerequisite(BaseModel):
    before: str
    after: str


@app.put("/api/knowledge-graph/prerequisites", status_code=204)
def save_prerequisite(edge: Prerequisite):
    graph = get_knowledge_graph()
    topics = {topic["id"] for topic in graph["topics"]}
    if edge.before == edge.after or not {edge.before, edge.after} <= topics:
        raise HTTPException(422, "Choose two different topics from the graph.")
    with library(JOBS_DIR) as db:
        db.execute("BEGIN IMMEDIATE")
        descendants = db.execute("""
            WITH RECURSIVE reachable(id) AS (
                SELECT ?
                UNION
                SELECT p.after_id FROM topic_prerequisites p JOIN reachable r ON p.before_id = r.id
            ) SELECT id FROM reachable WHERE id = ?
        """, (edge.after, edge.before)).fetchone()
        if descendants:
            raise HTTPException(409, "This prerequisite would create a cycle.")
        db.execute("INSERT OR IGNORE INTO topic_prerequisites VALUES (?, ?)", (edge.before, edge.after))


@app.delete("/api/knowledge-graph/prerequisites", status_code=204)
def remove_prerequisite(before: str, after: str):
    with library(JOBS_DIR) as db:
        db.execute("DELETE FROM topic_prerequisites WHERE before_id = ? AND after_id = ?", (before, after))


@app.get("/api/knowledge-graph/revision/{target}")
def get_revision_path(target: str):
    graph = get_knowledge_graph()
    if target not in {topic["id"] for topic in graph["topics"]}:
        raise HTTPException(404, "Topic not found.")
    return revision_path(graph, target)


class StudyQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    subject_id: int | None = None
    from_date: date | None = None
    to_date: date | None = None
    summary: bool = False
    conversation_id: int | None = Field(default=None, ge=1)
    job_ids: list[str] | None = None


class QuizConstraints(BaseModel):
    model_config = ConfigDict(extra="forbid")
    easy: int = Field(default=2, ge=0, le=10)
    medium: int = Field(default=2, ge=0, le=10)
    hard: int = Field(default=1, ge=0, le=10)
    minimum_topics: int = Field(default=2, ge=1, le=10)
    minimum_true_false: int = Field(default=1, ge=0, le=10)
    minimum_numerical: int = Field(default=0, ge=0, le=10)


class LibraryQuizConstraints(QuizConstraints):
    subject_id: int | None = None
    from_date: date | None = None
    to_date: date | None = None
    minimum_lectures: int = Field(default=2, ge=1, le=10)


class LectureQuizConstraints(QuizConstraints):
    topic_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{24}$")


class QuickQuiz(BaseModel):
    count: int = Field(ge=1, le=20)


class QuickLibraryQuiz(QuickQuiz):
    subject_id: int | None = None
    job_ids: list[str] = Field(default_factory=list)
    from_date: date | None = None
    to_date: date | None = None
    generated_after: datetime | None = None
    generated_before: datetime | None = None


@app.get("/api/jobs/{job_id}/quiz-topics")
def quiz_topics(job_id: UUID):
    _, job = read_job(job_id)
    if job["status"] != "complete":
        raise HTTPException(404, "Complete the lecture before choosing quiz topics.")
    headings = dict.fromkeys(passage["heading"] for passage in note_passages([job], JOBS_DIR))
    return [{"id": topic_key(job_id.hex, heading), "heading": heading} for heading in headings]


@app.post("/api/library/quizzes")
def create_library_quiz(constraints: QuickLibraryQuiz | LibraryQuizConstraints):
    if isinstance(constraints, QuickLibraryQuiz):
        start, end = constraints.from_date, constraints.to_date
        if start and end and start > end:
            raise HTTPException(422, "The start date must be on or before the end date.")
        lower, upper = constraints.generated_after, constraints.generated_before
        if any(bound and bound.utcoffset() is None for bound in (lower, upper)) or (
            lower and upper and lower >= upper
        ):
            raise HTTPException(422, "Enter a valid generation date range.")
        selected = set(constraints.job_ids)
        jobs = [
            job for job in scoped_lectures(constraints.subject_id, None, None)
            if (not selected or job["id"] in selected)
            and (not start or job["completed_at"][:10] >= start.isoformat())
            and (not end or job["completed_at"][:10] <= end.isoformat())
            and (not lower or datetime.fromisoformat(job["completed_at"]).astimezone(timezone.utc) >= lower)
            and (not upper or datetime.fromisoformat(job["completed_at"]).astimezone(timezone.utc) < upper)
        ]
        if selected - {job["id"] for job in jobs}:
            raise HTTPException(422, "Some selected notes are outside the quiz filters.")
        return build_quick_quiz(jobs, "library", constraints.count)
    jobs = scoped_lectures(constraints.subject_id, constraints.from_date, constraints.to_date)
    return build_quiz(jobs, constraints, "library", constraints.minimum_lectures)


@app.post("/api/jobs/{job_id}/quizzes")
def create_quiz(job_id: UUID, constraints: QuickQuiz | LectureQuizConstraints):
    _, job = read_job(job_id)
    if job["status"] != "complete":
        raise HTTPException(404, "Complete the lecture before generating a quiz.")
    if isinstance(constraints, QuickQuiz):
        return build_quick_quiz([job], job_id.hex, constraints.count)
    topic_id = constraints.topic_id
    if topic_id and constraints.minimum_topics != 1:
        raise HTTPException(422, "A topic quiz covers one note section. Set minimum note sections to one.")
    return build_quiz([job], constraints, job_id.hex, 0, topic_id=topic_id)


def build_quick_quiz(jobs, scope, count):
    passages = [{"id": index, **passage} for index, passage in enumerate(
        across_lectures(note_passages(jobs, JOBS_DIR), lambda passage: passage["job_id"]), 1
    )]
    if not passages:
        raise HTTPException(422, "No saved notes are available for this quiz.")
    sources = {p["id"]: {key: value for key, value in p.items() if key != "text"} for p in passages}
    try:
        candidates = generate_candidates(PROJECT_ROOT, passages[:24], min(30, count * 2), {"total": count})
    except Exception as error:
        logger.warning("Using quiz fallback after %s", type(error).__name__)
        candidates = []
    pool = validate_pool(candidates[:30], sources)
    lecture_order = list(dict.fromkeys(passage["job_id"] for passage in passages))
    lecture_id = lambda question: question["source"]["job_id"]
    model_prompts = {question["prompt"] for question in pool}
    if len(pool) < count or len({lecture_id(question) for question in pool}) < min(count, len(lecture_order)):
        fallback = validate_pool([*candidates[:30], *excerpt_questions(passages)], sources)[len(pool):]
        # Fill coverage gaps first. Keep model questions ahead of fallback questions within each lecture.
        pool.extend(fallback)
    if len(pool) < count:
        raise HTTPException(422, f"These notes support {len(pool)} questions. Choose a smaller quiz or use longer notes.")
    quiz_id = uuid4().hex
    selected = list(islice(across_lectures(pool, lecture_id, lecture_order), count))
    with library(JOBS_DIR) as db:
        db.execute("INSERT INTO quizzes VALUES (?, ?, ?)", (quiz_id, scope, json.dumps(selected)))
    return {
        "id": quiz_id, "status": "satisfied", "questions": public_quiz_questions(selected),
        "used_fallback": any(question["prompt"] not in model_prompts for question in selected),
    }


def build_quiz(jobs, constraints, scope, minimum_lectures, *, topic_id=None):
    counts = {level: getattr(constraints, level) for level in ("easy", "medium", "hard")}
    total = sum(counts.values())
    if not 1 <= total <= 10 or max(constraints.minimum_topics, constraints.minimum_true_false, minimum_lectures) > total:
        raise HTTPException(422, "Choose 1 to 10 questions. Each minimum must be within the total.")
    if constraints.minimum_true_false + constraints.minimum_numerical > total:
        raise HTTPException(422, "The true/false and numerical minimums together exceed the total questions.")
    if topic_id:
        selected_passages = [
            passage for passage in note_passages(jobs, JOBS_DIR)
            if topic_key(passage["job_id"], passage["heading"]) == topic_id
        ][:12]
        if not selected_passages:
            raise HTTPException(404, "This topic could not be found in the current notes.")
    else:
        selected_passages = retrieve(jobs, JOBS_DIR, "", summary=True)
    passages = [
        {"id": index, **passage}
        for index, passage in enumerate(selected_passages, 1)
    ]
    if not passages:
        raise HTTPException(422, "No saved notes match this quiz scope.")
    available_lectures = len({passage["job_id"] for passage in passages})
    if available_lectures < minimum_lectures:
        raise HTTPException(422, f"Only {available_lectures} lectures have notes in this scope. Lower the lecture minimum or broaden the filters.")
    try:
        candidates = generate_candidates(PROJECT_ROOT, passages, min(30, total * 3), constraints.model_dump())
    except ValueError as error:
        if str(error).startswith("Set GEMINI_API_KEY"):
            raise HTTPException(503, str(error)) from None
        raise HTTPException(502, "Gemini returned an invalid question pool. Try again.") from None
    except Exception:
        logger.exception("Quiz generation failed")
        raise HTTPException(502, "Could not generate quiz candidates. Try again.") from None
    sources = {p["id"]: {k: v for k, v in p.items() if k != "text"} for p in passages}
    pool = validate_pool(candidates[:30], sources)
    minimums = {
        "minimum_topics": constraints.minimum_topics,
        "minimum_true_false": constraints.minimum_true_false,
        "minimum_lectures": minimum_lectures,
        "minimum_numerical": constraints.minimum_numerical,
    }
    selected = select_questions(pool, counts, **minimums)
    if selected is None:
        available = {level: sum(q["difficulty"] == level for q in pool) for level in counts}
        suggestions = [f"Set {level} to {available[level]}" for level in counts if counts[level] > available[level]]
        if not suggestions:
            for key, label, floor in (
                ("minimum_topics", "note sections", 1), ("minimum_true_false", "true/false questions", 0),
                ("minimum_lectures", "lectures", 1), ("minimum_numerical", "numerical questions", 0),
            ):
                reduced = minimums[key] - 1
                if reduced >= floor and select_questions(pool, counts, **{**minimums, key: reduced}) is not None:
                    suggestions.append(f"Set minimum {label} to {reduced}")
        return {
            "status": "infeasible", "available": available,
            "message": "The candidate pool cannot satisfy this mix. Try reducing a minimum or a difficulty count.",
            "suggestions": suggestions,
        }
    quiz_id = uuid4().hex
    with library(JOBS_DIR) as db:
        db.execute("INSERT INTO quizzes VALUES (?, ?, ?)", (quiz_id, scope, json.dumps(selected)))
    return {
        "id": quiz_id, "status": "satisfied", "candidate_count": len(pool),
        "questions": public_quiz_questions(selected),
    }


def public_quiz_questions(questions):
    return [{key: value for key, value in question.items() if key not in {"answer", "explanation"}}
            for question in questions]


@app.get("/api/quizzes/{quiz_id}")
def get_saved_quiz(quiz_id: UUID):
    with library(JOBS_DIR) as db:
        row = db.execute("SELECT questions FROM quizzes WHERE id = ?", (quiz_id.hex,)).fetchone()
    if row is None:
        raise HTTPException(404, "Quiz not found.")
    return {"id": quiz_id.hex, "status": "satisfied", "questions": public_quiz_questions(json.loads(row["questions"]))}


class QuizSubmission(BaseModel):
    answers: list[StrictInt | str] = Field(max_length=20)
    elapsed_seconds: int = Field(ge=0)


@app.post("/api/quizzes/{quiz_id}/attempts")
def submit_quiz(quiz_id: UUID, attempt: QuizSubmission):
    with library(JOBS_DIR) as db:
        row = db.execute("SELECT questions FROM quizzes WHERE id = ?", (quiz_id.hex,)).fetchone()
        if row is None:
            raise HTTPException(404, "Quiz not found.")
        questions = json.loads(row["questions"])
        if len(attempt.answers) != len(questions):
            raise HTTPException(422, "Choose an answer for every question.")
        results = []
        for answer, question in zip(attempt.answers, questions):
            if question["kind"] == "numerical":
                try:
                    correct = numerical_answer(str(answer)) == numerical_answer(question["answer"])
                except ValueError as error:
                    raise HTTPException(422, str(error)) from None
            else:
                if not isinstance(answer, int) or not 0 <= answer < len(question["choices"]):
                    raise HTTPException(422, "Choose an answer for every multiple-choice question.")
                correct = answer == question["answer"]
            results.append({**question, "selected": answer, "correct": correct})
        result = {
            "score": sum(question["correct"] for question in results),
            "total": len(results), "elapsed_seconds": attempt.elapsed_seconds, "questions": results,
        }
        attempt_id = db.execute(
            "INSERT INTO quiz_attempts (quiz_id, result) VALUES (?, ?)", (quiz_id.hex, json.dumps(result))
        ).lastrowid
    return {**result, "id": attempt_id, "quiz_id": quiz_id.hex}


@app.get("/api/jobs/{job_id}/quiz-attempts")
def list_quiz_attempts(job_id: UUID):
    read_job(job_id)
    return quiz_attempts_for(job_id.hex)


@app.get("/api/library/quiz-attempts")
def list_library_quiz_attempts():
    return quiz_attempts_for("library")


def quiz_attempts_for(scope):
    with library(JOBS_DIR) as db:
        return [{**json.loads(row["result"]), "id": row["id"], "quiz_id": row["quiz_id"]} for row in db.execute("""
            SELECT a.id, a.quiz_id, a.result FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id
            WHERE q.job_id = ? ORDER BY a.id DESC LIMIT 20
        """, (scope,))]


class ConversationTitle(BaseModel):
    title: str = Field(min_length=1, max_length=100)


class NewConversation(ConversationTitle):
    subject_id: int | None = None


@app.get("/api/study-conversations")
def list_conversations():
    with library(JOBS_DIR) as db:
        return [dict(row) for row in db.execute(
            "SELECT id, title, subject_id FROM study_conversations ORDER BY id DESC"
        )]


@app.post("/api/study-conversations", status_code=201)
def create_conversation(conversation: NewConversation):
    title = conversation.title.strip()
    if not title:
        raise HTTPException(422, "Enter a conversation title.")
    try:
        with library(JOBS_DIR) as db:
            identifier = db.execute(
                "INSERT INTO study_conversations (title, subject_id) VALUES (?, ?)",
                (title, conversation.subject_id),
            ).lastrowid
    except IntegrityError:
        raise HTTPException(404, "Subject not found.") from None
    return {"id": identifier, "title": title, "subject_id": conversation.subject_id}


@app.patch("/api/study-conversations/{conversation_id}")
def rename_conversation(conversation_id: int, conversation: ConversationTitle):
    title = conversation.title.strip()
    if not title:
        raise HTTPException(422, "Enter a conversation title.")
    with library(JOBS_DIR) as db:
        if not db.execute("UPDATE study_conversations SET title = ? WHERE id = ?",
                          (title, conversation_id)).rowcount:
            raise HTTPException(404, "Conversation not found.")
    return {"title": title}


@app.delete("/api/study-conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int):
    with library(JOBS_DIR) as db:
        if not db.execute("DELETE FROM study_conversations WHERE id = ?", (conversation_id,)).rowcount:
            raise HTTPException(404, "Conversation not found.")


def conversation_turns(db, conversation_id, limit):
    return [json.loads(row["result"]) for row in db.execute(
        "SELECT result FROM conversation_turns WHERE conversation_id = ? ORDER BY id DESC LIMIT ?",
        (conversation_id, limit),
    )]


def scoped_lectures(subject_id, from_date, to_date):
    if from_date and to_date and from_date > to_date:
        raise HTTPException(422, "The start date must be on or before the end date.")
    start = from_date.isoformat() if from_date else None
    end = to_date.isoformat() if to_date else None
    jobs = []
    for job in list_jobs():
        if job["status"] != "complete" or (subject_id is not None and job.get("subject_id") != subject_id):
            continue
        lecture_date = job.get("lecture_date")
        if (start or end) and not lecture_date:
            continue
        if (start and lecture_date < start) or (end and lecture_date > end):
            continue
        jobs.append(job)
    return jobs


@app.get("/api/study-chat")
def study_chat_history(conversation_id: int | None = None):
    with library(JOBS_DIR) as db:
        if conversation_id is not None:
            return conversation_turns(db, conversation_id, 30)
        return [json.loads(row["result"]) for row in db.execute(
            "SELECT result FROM study_turns ORDER BY id DESC LIMIT 30"
        )]


@app.post("/api/study-chat")
def study_chat(query: StudyQuestion):
    question = query.question.strip()
    if not question:
        raise HTTPException(422, "Enter a study question.")
    subject_id = query.subject_id
    history = []
    if query.conversation_id is not None:
        with library(JOBS_DIR) as db:
            thread = db.execute("SELECT subject_id FROM study_conversations WHERE id = ?",
                                (query.conversation_id,)).fetchone()
            if thread is None:
                raise HTTPException(404, "Conversation not found.")
            if query.job_ids is None:
                subject_id = thread["subject_id"]
            history = list(reversed(conversation_turns(db, query.conversation_id, 3)))
    attached = query.job_ids if query.job_ids is not None else (history[-1].get("job_ids") if history else None)
    if subject_id is None and not attached:
        matches = [
            folder["id"] for folder in list_subjects()
            if re.search(r"\b" + re.escape(folder["name"]) + r"\b", question, re.I)
        ]
        if len(matches) == 1:
            subject_id = matches[0]
    jobs = scoped_lectures(subject_id, query.from_date, query.to_date)
    for match in re.finditer(
        r"\b(after|since|before|through|on)\s+(\d{4}-\d{2}-\d{2}|[A-Za-z]+\s+\d{1,2}(?:,?\s+\d{4})?)",
        question, re.I,
    ):
        operator, raw_date = match[1].lower(), match[2].replace(",", "")
        try:
            if raw_date[0].isdigit():
                day = date.fromisoformat(raw_date)
            else:
                if len(raw_date.split()) == 2:
                    raw_date += f" {date.today().year}"
                fmt = "%B %d %Y" if len(raw_date.split()[0]) > 3 else "%b %d %Y"
                day = datetime.strptime(raw_date, fmt).date()
        except ValueError:
            continue
        compare = {
            "after": lambda value: value > day.isoformat(), "since": lambda value: value >= day.isoformat(),
            "before": lambda value: value < day.isoformat(), "through": lambda value: value <= day.isoformat(),
            "on": lambda value: value == day.isoformat(),
        }[operator]
        jobs = [job for job in jobs if compare(job["completed_at"][:10])]
    if attached:
        selected = set(attached)
        jobs = [job for job in jobs if job["id"] in selected]
        eligible = {job["id"] for job in jobs}
        history = [turn for turn in history if set(turn.get("job_ids") or []) == selected
                   and turn["sources"] and all(source["job_id"] in eligible for source in turn["sources"])]
    elif jobs:
        normalized_question = " ".join(re.findall(r"\w+", question.casefold()))
        named_jobs = set()
        for passage in note_passages(jobs, JOBS_DIR):
            title = " ".join(re.findall(r"\w+", passage["title"].casefold()))
            if len(title) >= 8 and f" {title} " in f" {normalized_question} ":
                named_jobs.add(passage["job_id"])
        if named_jobs:
            jobs = [job for job in jobs if job["id"] in named_jobs]
            history = []
    quiz = None
    quiz_count = re.search(r"\b(?:generate|create|make)\s+(\d+)\s+(?:quiz\s+)?questions\b", question, re.I)
    if quiz_count:
        count = int(quiz_count[1])
        if not 1 <= count <= 20:
            raise HTTPException(422, "Choose 1 to 20 questions.")
        quiz = build_quick_quiz(jobs, "library", count)
    search = question
    if history and re.search(r"\b(it|that|those|these|they|them|its|same|previous|again)\b", question, re.I):
        search += " " + history[-1]["question"]
    passages = retrieve(jobs, JOBS_DIR, search, query.summary)
    if quiz:
        answer, sources = f"Your {len(quiz['questions'])}-question practice quiz is ready.", []
    elif re.search(r"\b(?:all|every)\s+(?:the\s+)?(?:formulas|equations)\b", question, re.I):
        answer, sources = collect_formulas(jobs, JOBS_DIR)
    elif not passages:
        answer, sources = "No matching passages were found in the saved notes for this question and scope.", []
    else:
        sources = [{"id": index, **passage} for index, passage in enumerate(passages, 1)]
        try:
            context = [{"question": turn["question"], "answer": turn["answer"][:1500]} for turn in history]
            answer = generate_answer(PROJECT_ROOT, question, sources, query.summary, context)
        except ValueError as error:
            raise HTTPException(503, str(error)) from None
        except Exception:
            logger.exception("Study chat generation failed")
            raise HTTPException(502, "Could not generate an answer. Check the Gemini connection and try again.") from None
    result = {
        "question": question,
        "job_ids": attached,
        "answer": normalize_display_math(answer),
        "sources": [{key: value for key, value in source.items() if key != "text"} for source in sources],
    }
    by_id = {job["id"]: job for job in jobs}
    folders = {folder["id"]: folder["name"] for folder in list_subjects()} if sources else {}
    for source in result["sources"]:
        job = by_id[source["job_id"]]
        source.update(subject=folders.get(job.get("subject_id")), lecture_date=job.get("lecture_date"))
    if quiz:
        result["quiz_id"] = quiz["id"]
    try:
        with library(JOBS_DIR) as db:
            if query.conversation_id is None:
                db.execute("INSERT INTO study_turns (result) VALUES (?)", (json.dumps(result),))
            else:
                db.execute("INSERT INTO conversation_turns (conversation_id, result) VALUES (?, ?)",
                           (query.conversation_id, json.dumps(result)))
    except IntegrityError:
        raise HTTPException(404, "The conversation was deleted before the answer could be saved.") from None
    return result


class LectureMetadata(BaseModel):
    subject_id: int | None = None
    lecture_date: date | None = None


@app.get("/api/subjects")
def list_subjects():
    with library(JOBS_DIR) as db:
        return [dict(row) for row in db.execute("SELECT id, name FROM subjects ORDER BY name")]


@app.post("/api/subjects", status_code=201)
@app.put("/api/subjects/{subject_id}")
def save_subject(subject: SubjectName, subject_id: int | None = None):
    name = subject.name.strip()
    if not 1 <= len(name) <= 80:
        raise HTTPException(422, "Enter a subject name of 1 to 80 characters.")
    try:
        with library(JOBS_DIR) as db:
            if subject_id is None:
                subject_id = db.execute("INSERT INTO subjects (name) VALUES (?)", (name,)).lastrowid
            elif not db.execute("UPDATE subjects SET name = ? WHERE id = ?", (name, subject_id)).rowcount:
                raise HTTPException(404, "Subject not found.")
    except IntegrityError:
        raise HTTPException(409, "A subject with that name already exists.") from None
    return {"id": subject_id, "name": name}


@app.delete("/api/subjects/{subject_id}", status_code=204)
def delete_subject(subject_id: int):
    with library(JOBS_DIR) as db:
        if not db.execute("DELETE FROM subjects WHERE id = ?", (subject_id,)).rowcount:
            raise HTTPException(404, "Subject not found.")


@app.put("/api/jobs/{job_id}/metadata")
def save_metadata(job_id: UUID, metadata: LectureMetadata):
    read_job(job_id)
    values = metadata.model_dump(mode="json")
    try:
        with library(JOBS_DIR) as db:
            db.execute("""
                INSERT INTO lecture_metadata (job_id, subject_id, lecture_date) VALUES (?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    subject_id = excluded.subject_id, lecture_date = excluded.lecture_date
            """, (job_id.hex, values["subject_id"], values["lecture_date"]))
    except IntegrityError:
        raise HTTPException(404, "Subject not found.") from None
    return values


class SubjectAssignment(BaseModel):
    subject_id: int | None


def assign_subject(job_id, assignment, *, new_job=False):
    if not new_job:
        read_job(job_id)
    try:
        with library(JOBS_DIR) as db:
            db.execute("""
                INSERT INTO lecture_metadata (job_id, subject_id) VALUES (?, ?)
                ON CONFLICT(job_id) DO UPDATE SET subject_id = excluded.subject_id
            """, (job_id.hex, assignment.subject_id))
    except IntegrityError:
        raise HTTPException(404, "Subject not found.") from None
    return assignment


@app.patch("/api/jobs/{job_id}/subject")
def move_note(job_id: UUID, assignment: SubjectAssignment):
    return assign_subject(job_id, assignment)


@app.get("/api/jobs/{job_id}/video")
def get_video(job_id: UUID):
    workspace, job = read_job(job_id)
    video = original_video(workspace)
    if job["status"] != "complete" or video is None:
        raise HTTPException(404, "The original lecture video is unavailable.")
    return FileResponse(video)


def lecture_cards(job_id):
    _, notes = read_final_notes(job_id)
    return extract_flashcards(notes)


@app.get("/api/jobs/{job_id}/flashcards")
def get_flashcards(job_id: UUID):
    cards = lecture_cards(job_id)
    with library(JOBS_DIR) as db:
        due_dates = dict(db.execute(
            "SELECT card_id, due_at FROM flashcard_reviews WHERE job_id = ?", (job_id.hex,)
        ).fetchall())
    return [{**card, "due_at": due_dates.get(card["id"])} for card in cards]


class ReviewGrade(BaseModel):
    grade: Literal["again", "hard", "good"]


@app.post("/api/jobs/{job_id}/flashcards/{card_id}/review")
def review_flashcard(job_id: UUID, card_id: str, review: ReviewGrade):
    if not any(card["id"] == card_id for card in lecture_cards(job_id)):
        raise HTTPException(404, "Flashcard not found.")
    now = datetime.now(timezone.utc)
    with library(JOBS_DIR) as db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("""
            SELECT interval_days, due_at FROM flashcard_reviews WHERE job_id = ? AND card_id = ?
        """, (job_id.hex, card_id)).fetchone()
        if previous and datetime.fromisoformat(previous["due_at"]) > now:
            return {"due_at": previous["due_at"]}
        interval = {"again": 0, "hard": 1, "good": 2}[review.grade]
        if review.grade == "good" and previous:
            interval = min(90, max(2, previous["interval_days"] * 2))
        delay = timedelta(days=interval) if interval else timedelta(minutes=10)
        due_at = (now + delay).isoformat()
        db.execute("""
            INSERT INTO flashcard_reviews (job_id, card_id, interval_days, due_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(job_id, card_id) DO UPDATE SET
                interval_days = excluded.interval_days, due_at = excluded.due_at
        """, (job_id.hex, card_id, interval, due_at))
    return {"due_at": due_at}


@app.get("/api/jobs/{job_id}/evidence")
def get_evidence(job_id: UUID):
    workspace, job = read_job(job_id)
    fusion = workspace / "outputs" / "fusion" / "lecture.json"
    if job["status"] != "complete" or not fusion.is_file():
        raise HTTPException(404, "Processing evidence is unavailable for this lecture.")
    crops = {}
    for path in sorted((workspace / "outputs" / "math_regions" / "lecture").glob("*.jpg")):
        match = CROP_NAME.fullmatch(path.name)
        if match and path.is_file():
            crops.setdefault(match[1], []).append(path.name)
    return [
        {
            "filename": Path(record["keyframe"]).name,
            "timestamp": record["timestamp"],
            "transcript": record["transcript"],
            "ocr_predictions": record["ocr_predictions"],
            "crops": crops.get(Path(record["keyframe"]).stem, []),
        }
        for record in json.loads(fusion.read_text(encoding="utf-8"))
    ]


@app.get("/api/jobs/{job_id}/sampled-frames")
def get_sampled_frames(job_id: UUID, page: int = Query(default=1, ge=1)):
    workspace, job = read_job(job_id)
    if job["status"] != "complete":
        raise HTTPException(404, "Sampled frames are unavailable for this lecture.")
    frames = []
    directory = workspace / "outputs" / "sampled_frames" / "lecture"
    for path in directory.glob("*.jpg"):
        match = SAMPLE_NAME.fullmatch(path.name)
        if match and path.is_file():
            frames.append({"filename": path.name, "timestamp": float(match[1])})
    frames.sort(key=lambda frame: (frame["timestamp"], frame["filename"]))
    page_size = 24
    start = (page - 1) * page_size
    return {"total": len(frames), "page_size": page_size, "frames": frames[start:start + page_size]}


@app.get("/api/jobs/{job_id}/inspection-images/{kind}/{filename}")
def get_inspection_image(job_id: UUID, kind: Literal["sampled", "crop"], filename: str):
    workspace, job = read_job(job_id)
    directory, pattern = ("sampled_frames", SAMPLE_NAME) if kind == "sampled" else ("math_regions", CROP_NAME)
    if job["status"] != "complete" or not pattern.fullmatch(filename):
        raise HTTPException(404, "Inspection image not found.")
    image = workspace / "outputs" / directory / "lecture" / filename
    if not image.is_file():
        raise HTTPException(404, "Inspection image not found.")
    return FileResponse(image, media_type="image/jpeg")


@app.get("/api/jobs/{job_id}/transcript")
def get_transcript(job_id: UUID):
    workspace, job = read_job(job_id)
    directory = workspace / "outputs" / "transcripts"
    structured = directory / "lecture.json"
    plain = directory / "lecture.txt"
    if job["status"] != "complete":
        raise HTTPException(404, "The transcript is not available yet.")
    if structured.is_file():
        transcript = json.loads(structured.read_text(encoding="utf-8"))
        segments = transcript.get("segments", []) if isinstance(transcript, dict) else transcript
        return {"segments": segments}
    if plain.is_file():
        text = plain.read_text(encoding="utf-8")
        return {"segments": [
            {"start": None, "end": None, "text": line.strip()}
            for line in text.splitlines() if line.strip()
        ]}
    raise HTTPException(404, "No transcript was saved for this lecture.")


@app.get("/api/jobs/{job_id}/evaluation")
def evaluate_saved_run(job_id: UUID):
    workspace, job = read_job(job_id)
    if job["status"] != "complete":
        raise HTTPException(404, "Evaluation evidence is available for completed lectures.")
    outputs = workspace / "outputs"
    transcript_dir = outputs / "transcripts"
    has_transcript = any((transcript_dir / name).is_file() for name in ("lecture.json", "lecture.txt"))
    segments = get_transcript(job_id)["segments"] if has_transcript else []
    frames = get_evidence(job_id) if (outputs / "fusion" / "lecture.json").is_file() else None
    samples = get_sampled_frames(job_id, page=1)["total"]
    return {
        "source_mode": job.get("source_mode", "upload"),
        "transcript_segments": len(segments) if has_transcript else None,
        "timestamped_segments": sum(segment["start"] is not None for segment in segments),
        "sampled_frames": samples,
        "keyframes": len(frames) if frames is not None else None,
        "keyframes_with_speech": sum(bool(frame["transcript"]) for frame in frames or []),
        "equation_crops": sum(len(frame["crops"]) for frame in frames or []),
        "ocr_predictions": sum(len(frame["ocr_predictions"]) for frame in frames or []),
        "timeline": job.get("timeline", []),
    }


@app.get("/api/jobs/{job_id}/notes")
def get_notes(job_id: UUID, download: bool = False):
    _, markdown = read_final_notes(job_id)
    headers = {"Content-Disposition": 'attachment; filename="lecture-notes.md"'} if download else None
    return Response(markdown, media_type="text/markdown", headers=headers)


def read_final_notes(job_id):
    workspace, job = read_job(job_id)
    notes = read_note(JOBS_DIR, job_id.hex) if job["status"] == "complete" else None
    if notes is None:
        raise HTTPException(404, "Notes are not available yet.")
    return workspace, normalize_display_math(notes)


def original_note(job_id):
    workspace, job = read_job(job_id)
    path = workspace / "outputs" / "final_notes" / "lecture.md"
    if job["status"] != "complete" or not path.is_file():
        raise HTTPException(404, "Notes are not available yet.")
    return path


@app.get("/api/jobs/{job_id}/note-versions")
def note_versions(job_id: UUID):
    original = original_note(job_id)
    with library(JOBS_DIR) as db:
        versions = [dict(row) for row in db.execute(
            "SELECT id, created_at FROM note_versions WHERE job_id = ? ORDER BY id DESC", (job_id.hex,)
        )]
    return [*versions, {
        "id": 0, "created_at": datetime.fromtimestamp(original.stat().st_mtime, timezone.utc).isoformat(),
    }]


@app.get("/api/jobs/{job_id}/note-versions/{version}")
def get_note_version(job_id: UUID, version: int):
    original = original_note(job_id)
    if version == 0:
        return {"markdown": normalize_display_math(original.read_text(encoding="utf-8"))}
    with library(JOBS_DIR) as db:
        row = db.execute(
            "SELECT markdown FROM note_versions WHERE job_id = ? AND id = ?", (job_id.hex, version)
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Note version not found.")
    return {"markdown": row["markdown"]}


class NoteEdit(BaseModel):
    markdown: str = Field(min_length=1, max_length=250_000)
    base_version: int = Field(ge=0)


@app.post("/api/jobs/{job_id}/note-versions", status_code=201)
def save_note_version(job_id: UUID, edit: NoteEdit):
    original_note(job_id)
    if not edit.markdown.strip():
        raise HTTPException(422, "Notes cannot be empty.")
    markdown = normalize_display_math(edit.markdown)
    with library(JOBS_DIR) as db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute(
            "SELECT COALESCE(MAX(id), 0) FROM note_versions WHERE job_id = ?", (job_id.hex,)
        ).fetchone()[0]
        if current != edit.base_version:
            raise HTTPException(409, "The notes changed in another session. Reopen the editor before saving.")
        version = db.execute(
            "INSERT INTO note_versions (job_id, markdown, created_at) VALUES (?, ?, ?)",
            (job_id.hex, markdown, datetime.now(timezone.utc).isoformat()),
        ).lastrowid
    return {"id": version, "markdown": markdown}


@app.get("/api/jobs/{job_id}/notes-bundle")
def get_notes_bundle(job_id: UUID):
    workspace, markdown = read_final_notes(job_id)
    frame_dir = workspace / "outputs" / "detected_keyframes" / "lecture"
    archive = SpooledTemporaryFile(max_size=8 * 1024 * 1024)
    try:
        with ZipFile(archive, mode="w") as bundle:
            included = set()

            def rewrite_image(match):
                filename = match["filename"]
                image = frame_dir / filename
                if not image.is_file():
                    return match[0]
                if filename not in included:
                    bundle.write(image, f"images/{filename}")
                    included.add(filename)
                return f"(images/{filename})"

            markdown = re.sub(
                r"\(\.\./detected_keyframes/lecture/(?P<filename>keyframe_\d+_\d+(?:\.\d+)?s\.jpg)\)",
                rewrite_image, markdown,
            )
            bundle.writestr("lecture-notes.md", markdown)
        archive.seek(0)
    except BaseException:
        archive.close()
        raise
    return StreamingResponse(
        iter(lambda: archive.read(64 * 1024), b""),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="lecture-notes.zip"'},
        background=BackgroundTask(archive.close),
    )


def audio_workspace(job_id):
    workspace, job = read_job(job_id)
    if job["status"] != "complete":
        raise HTTPException(404, "Complete the lecture before generating audio.")
    return workspace / "outputs"


@app.get("/api/jobs/{job_id}/audio-lesson")
def get_audio_lesson(job_id: UUID):
    directory = audio_workspace(job_id) / "audio_lesson"
    pointer = directory / "current.json"
    if not pointer.is_file():
        return None
    return json.loads(pointer.read_text(encoding="utf-8"))


@app.post("/api/jobs/{job_id}/audio-lesson")
def create_audio_lesson(job_id: UUID, regenerate: bool = False):
    outputs = audio_workspace(job_id)
    if not audio_lock.acquire(blocking=False):
        raise HTTPException(409, "An audio lesson is already being generated. Try again shortly.")
    try:
        existing = get_audio_lesson(job_id)
        if existing and not regenerate:
            return existing
        _, notes = read_final_notes(job_id)
        if os.name != "nt":
            raise HTTPException(503, "Audio lessons currently require the Windows speech engine.")
        directory = outputs / "audio_lesson"
        directory.mkdir(parents=True, exist_ok=True)
        version = uuid4().hex
        try:
            with TemporaryDirectory(dir=directory) as temporary:
                staging = Path(temporary).resolve()
                script = staging / "script.txt"
                audio = staging / "lesson.wav"
                script.write_text(write_script(PROJECT_ROOT, notes), encoding="utf-8")
                duration = synthesize(script, audio)
                result = {"version": version, "duration_seconds": duration}
                script.replace(directory / f"{version}.txt")
                audio.replace(directory / f"{version}.wav")
                pointer = staging / "current.json"
                pointer.write_text(json.dumps(result), encoding="utf-8")
                pointer.replace(directory / "current.json")
                return result
        except ValueError as error:
            raise HTTPException(503, str(error)) from None
        except Exception:
            logger.exception("Audio lesson generation failed")
            raise HTTPException(502, "Could not generate the audio lesson. Check Gemini and the Windows speech engine.") from None
    finally:
        audio_lock.release()


@app.get("/api/jobs/{job_id}/audio-lesson/{version}/{artifact}")
def get_audio_artifact(job_id: UUID, version: UUID, artifact: Literal["lesson.wav", "script.txt"], download: bool = False):
    directory = audio_workspace(job_id) / "audio_lesson"
    suffix = Path(artifact).suffix
    path = directory / f"{version.hex}{suffix}"
    if not path.is_file():
        raise HTTPException(404, "Audio lesson file not found.")
    media_type = "audio/wav" if suffix == ".wav" else "text/plain"
    return FileResponse(path, media_type=media_type, filename=artifact if download else None)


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
