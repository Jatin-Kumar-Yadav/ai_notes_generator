import asyncio
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

import httpx

from backend import main
from src.notes.flashcards import extract_flashcards
from src.pipeline.progress import frame_progress


class WebJobTest(unittest.TestCase):
    def test_note_scope_and_saved_revision(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(main, "JOBS_DIR", root):
                ids = []
                for title, day, formula in [("Linear Equations", "2026-10-01", "x = 5"),
                                            ("Related Rates", "2026-10-03", r"Q = \frac{dV}{dt}")]:
                    identifier = uuid4().hex
                    ids.append(identifier)
                    workspace = root / identifier
                    notes = workspace / "outputs/final_notes"
                    notes.mkdir(parents=True)
                    (notes / "lecture.md").write_text(
                        f"# {title}\n\n## Rate of Change\n\n$$\n{formula}\n$$\n\n"
                        "The rate of change measures how one quantity changes with another.\n",
                        encoding="utf-8",
                    )
                    main.save_job(workspace, id=identifier, status="complete", filename=title,
                                  created_at="2026-09-01", completed_at=day)
                scoped = main.study_chat(main.StudyQuestion(question="Find all the formulas", job_ids=ids[:1]))
                self.assertEqual({source["job_id"] for source in scoped["sources"]}, {ids[0]})
                all_notes = main.study_chat(main.StudyQuestion(question="Find all the formulas", job_ids=[]))
                self.assertEqual({source["job_id"] for source in all_notes["sources"]}, set(ids))
                with patch.object(main, "generate_candidates", return_value=[]):
                    quiz = main.create_library_quiz(main.QuickLibraryQuiz(count=1, from_date="2026-10-02"))
                    self.assertEqual(quiz["questions"][0]["source"]["job_id"], ids[1])
                    local_day = main.create_library_quiz(main.QuickLibraryQuiz(
                        count=1, generated_after="2026-10-02T18:30:00Z", generated_before="2026-10-03T18:30:00Z",
                    ))
                    self.assertEqual(local_day["questions"][0]["source"]["job_id"], ids[1])
                    action = main.study_chat(main.StudyQuestion(question="Generate 1 quiz questions", job_ids=ids[:1]))
                    self.assertTrue(action["quiz_id"])
                from backend.quiz import Question

                candidates = [Question(
                    prompt=f"Provider question {index}", choices=["True", "False"], answer=0,
                    explanation="Taken from Related Rates", difficulty="easy", kind="true_false", source=1,
                ) for index in range(2)]
                with patch.object(main, "generate_candidates", return_value=candidates):
                    balanced = main.create_library_quiz(main.QuickLibraryQuiz(count=2, job_ids=ids))
                    self.assertTrue(balanced["used_fallback"])
                    self.assertEqual({item["source"]["job_id"] for item in balanced["questions"]}, set(ids))
                recent = main.study_chat(main.StudyQuestion(question="Find all formulas after 2026-10-01"))
                self.assertEqual({source["job_id"] for source in recent["sources"]}, {ids[1]})
                plan = main.create_revision_plan(main.RevisionSelection(job_ids=ids))
                topics = [topic for topic in plan["topics"] if topic["title"] == "Rate of Change"]
                self.assertEqual(len(topics), 1)
                self.assertEqual(len(topics[0]["sources"]), 2)
                main.update_revision_topic(UUID(plan["id"]), topics[0]["id"], main.TopicCompletion(complete=True))
                self.assertTrue(main.list_revision_plans()[0]["topics"][0]["complete"])

    def test_progress_uses_frame_counts_and_measured_durations(self):
        start = (datetime.now(timezone.utc) - timedelta(seconds=4)).isoformat()
        history = [{"status": "complete", "timeline": [
            {"stage": stage, "status": "complete", "duration_seconds": 10} for stage in main.VIDEO_STAGES
        ]}]
        job = {"timeline": [{"stage": "Sampling video frames", "started_at": start}]}
        with patch.object(main, "list_jobs", return_value=history):
            progress = main.processing_progress(job, {"completed": 10, "total": 20})
            self.assertEqual(progress["percent"], 28)
            self.assertEqual(progress["eta_seconds"], 64)

    def test_progress_event_persists_frame_count(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict("os.environ", {"LECTURE_WORKSPACE": folder}):
            report = frame_progress("Sampled frames", 55, video_seconds=27)
            report(10)
            self.assertEqual(main.frame_counts(Path(folder)), {
                "label": "Sampled frames", "completed": 10, "total": 55, "video_seconds": 27,
            })
            report(55)
            self.assertEqual(main.frame_counts(Path(folder))["completed"], 55)

    def test_flashcards_keep_formulas_and_concept_bullets(self):
        cards = extract_flashcards(
            "## Key Concepts\n"
            r"- **Volumetric Flow Rate ($\frac{dV}{dt}$):** The volume passing a point per unit time." "\n"
            "- Use the chain rule when a quantity depends on a second changing quantity.\n"
            "$$\n" r"Q = \frac{dV}{dt}" "\n$$\n"
        )
        self.assertTrue(any(r"$\frac{dV}{dt}$" in card["question"] for card in cards))
        self.assertTrue(any("chain rule" in card["answer"] for card in cards))
        self.assertTrue(any(card["answer"].startswith("$$\n") for card in cards))

    def test_count_only_quiz_falls_back_to_saved_notes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            job_id = uuid4()
            workspace = root / job_id.hex
            notes = workspace / "outputs/final_notes"
            notes.mkdir(parents=True)
            (notes / "lecture.md").write_text(
                "# Linear equations\n\n## Equality\n"
                "Subtracting the same number from both sides preserves the equality.\n\n"
                "Dividing both sides by the same nonzero number preserves the equality.\n",
                encoding="utf-8",
            )
            main.save_job(workspace, id=job_id.hex, status="complete", filename="Algebra")
            with patch.object(main, "JOBS_DIR", root), patch.object(
                main, "generate_candidates", side_effect=RuntimeError("provider unavailable")
            ):
                quiz = main.create_quiz(job_id, main.QuickQuiz(count=2))
                self.assertTrue(quiz["used_fallback"])
                self.assertEqual(len(quiz["questions"]), 2)
                self.assertEqual(main.get_saved_quiz(UUID(quiz["id"]))["questions"], quiz["questions"])

    def test_subject_assignment_at_queue_and_move_preserves_date(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(main, "JOBS_DIR", root), patch.object(main, "executor", Mock()), patch.object(main, "active_jobs", set()):
                maths = main.save_subject(main.SubjectName(name="Mathematics"))
                reasoning = main.save_subject(main.SubjectName(name="Reasoning"))
                job = main.create_youtube_job(main.YouTubeSource(
                    url="https://youtu.be/AbCdEfGhI_1", authorized=True, transcript="A saved transcript.",
                    subject_id=maths["id"],
                ))
                self.assertEqual(main.list_jobs()[0]["subject_id"], maths["id"])
                identifier = UUID(job["id"])
                main.save_metadata(identifier, main.LectureMetadata(subject_id=maths["id"], lecture_date="2026-10-01"))
                main.move_note(identifier, main.SubjectAssignment(subject_id=reasoning["id"]))
                self.assertEqual(main.list_jobs()[0]["subject_id"], reasoning["id"])
                self.assertEqual(main.list_jobs()[0]["lecture_date"], "2026-10-01")

    def test_queued_transcript_remains_retryable_after_interruption(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            executor = Mock()
            with patch.object(main, "JOBS_DIR", root), patch.object(main, "executor", executor), patch.object(main, "active_jobs", set()):
                original = main.create_youtube_job(main.YouTubeSource(
                    url="https://youtu.be/AbCdEfGhI_1", authorized=True, transcript="A saved transcript.",
                ))
                main.active_jobs.clear()
                identifier = UUID(original["id"])
                self.assertTrue(main.get_job(identifier)["can_retry"])
                retried = main.retry_job(identifier)
                self.assertEqual(retried["retry_of"], original["id"])
                self.assertEqual(executor.submit.call_args.args[-1], "A saved transcript.")

    def test_library_skips_damaged_manifests_and_finds_retry_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            parent = uuid4()
            retry = uuid4()
            damaged = uuid4()
            source = root / parent.hex / "data/videos/lecture.mp4"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"original upload")
            for identifier, content in [
                (parent, {"id": parent.hex, "filename": "Lecture", "status": "failed", "created_at": "2026-11-09"}),
                (retry, {"id": retry.hex, "filename": "Lecture", "status": "queued", "created_at": "2026-11-10", "retry_of": parent.hex}),
                (damaged, None),
            ]:
                path = root / identifier.hex / "job.json"
                path.parent.mkdir(exist_ok=True)
                path.write_text(json.dumps(content) if content else "{", encoding="utf-8")
            with patch.object(main, "JOBS_DIR", root), self.assertLogs(main.logger, level="WARNING"):
                self.assertEqual([job["id"] for job in main.list_jobs()], [retry.hex, parent.hex])
                self.assertTrue(main.get_job(retry)["can_retry"])

    def test_upload_progress_and_artifacts(self):
        stage_started = Event()
        resume = Event()

        def pipeline(video, *, workspace, on_stage, on_warning):
            self.assertEqual(video.name, "lecture.mp4")
            self.assertEqual(video.read_bytes(), b"sample video")
            on_stage("Transcribing speech")
            on_warning("Example processing warning.")
            stage_started.set()
            if not resume.wait(5):
                raise TimeoutError("Test did not release the processing stage")
            notes = workspace / "outputs/final_notes/lecture.md"
            notes.parent.mkdir(parents=True)
            notes.write_text(
                "# Test lecture\n\n$y = 2x$\n\n"
                "$$f(x) = \\begin{cases}\n"
                "2x, & x < 0 \\\\\n"
                "0, & x \\ge 0\n"
                "\\end{cases}$$\n\n## Worked examples\n",
                encoding="utf-8",
            )
            frame = workspace / "outputs/detected_keyframes/lecture/keyframe_001_16.00s.jpg"
            frame.parent.mkdir(parents=True)
            frame.write_bytes(b"test JPEG")
            return notes

        async def check(executor):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=main.app),
                base_url="http://testserver",
            ) as client:
                headers = {"Content-Type": "application/octet-stream"}
                invalid = await client.post("/api/jobs?filename=notes.txt", headers=headers, content=b"x")
                self.assertEqual(invalid.status_code, 415)
                empty = await client.post("/api/jobs?filename=lecture.mp4", headers=headers, content=b"")
                self.assertEqual(empty.status_code, 400)

                response = await client.post(
                    "/api/jobs", params={"filename": "../Test Lecture.MP4"},
                    headers=headers, content=b"sample video",
                )
                self.assertEqual(response.status_code, 202)
                job = response.json()
                self.assertEqual(job["filename"], "Test Lecture.MP4")
                self.assertEqual(job["status"], "queued")
                self.assertTrue(await asyncio.to_thread(stage_started.wait, 5))
                path = f'/api/jobs/{job["id"]}'
                running = (await client.get(path)).json()
                self.assertEqual(running["stage"], "Transcribing speech")
                self.assertEqual((await client.get(f"{path}/notes")).status_code, 404)

                resume.set()
                await asyncio.wrap_future(executor.submit(lambda: None))
                completed = (await client.get(path)).json()
                self.assertEqual(completed["status"], "complete")
                self.assertEqual(completed["timeline"][0]["status"], "complete")
                self.assertEqual(completed["timeline"][0]["warnings"], ["Example processing warning."])
                notes = await client.get(f"{path}/notes?download=true")
                self.assertIn("$y = 2x$", notes.text)
                self.assertIn("$$\nf(x) = \\begin{cases}\n", notes.text)
                self.assertIn("2x, & x < 0 \\\\\n", notes.text)
                self.assertIn("\\end{cases}\n$$\n\n## Worked examples", notes.text)
                self.assertEqual((await client.get(f"{path}/notes")).text, notes.text)
                self.assertIn("attachment", notes.headers["content-disposition"])
                frame = await client.get(f"{path}/frames/keyframe_001_16.00s.jpg")
                self.assertEqual(frame.content, b"test JPEG")
                self.assertEqual((await client.get(f"{path}/frames/job.json")).status_code, 404)

        with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(max_workers=1) as executor:
            with patch.object(main, "JOBS_DIR", Path(folder)), patch.object(main, "executor", executor):
                with patch.object(main, "run_pipeline", pipeline):
                    try:
                        asyncio.run(check(executor))
                    finally:
                        resume.set()
