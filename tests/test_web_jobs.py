import asyncio
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

import httpx

from backend import main


class WebJobTest(unittest.TestCase):
    def test_upload_progress_and_artifacts(self):
        stage_started = Event()
        resume = Event()

        def pipeline(video, *, workspace, on_stage):
            self.assertEqual(video.name, "lecture.mp4")
            self.assertEqual(video.read_bytes(), b"sample video")
            on_stage("Transcribing speech")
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
                self.assertEqual((await client.get(path)).json()["status"], "complete")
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
