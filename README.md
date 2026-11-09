# AI Notes Generator

Generate study notes from a local lecture video by pairing timestamped speech with screenshots and recognized equations. The current workflow is designed for English math lectures.

## Open the local web app

Complete steps 1–3 below, then build the browser interface with Node.js:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [Lecture Notes](http://127.0.0.1:8000), choose a lecture, and click **Generate notes**. Keep the local server running. The page shows the current processing stage and opens the notes when they're ready. Bookmark the lecture URL to reopen it later.

The browser renders the math and screenshots. The Markdown download contains the note text and relative screenshot links. The matching images are in the run folder.

## Run a lecture on Windows

1. Use Python 3.13 for the main pipeline. If you already have the project's `.venv`, reuse it. For a fresh environment, run:

   ```powershell
   py -3.13 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Create a local `.env` from `.env.example` and set `GEMINI_API_KEY`. The notes stage sends the transcript, selected screenshots, and OCR predictions to Gemini. Faster-whisper may download its model on the first run.
3. For equation OCR, use the separate Python 3.10 UniMERNet environment at `.venv_unimernet`. The [UniMERNet setup guide](UniMERNet/README.md) covers its dependencies and models. The local Tiny configuration expects the checkpoint `unimernet_tiny.pth` and its companion model files under `UniMERNet/models/unimernet/`. Use `--ocr-python` if your UniMERNet interpreter is elsewhere. The pipeline can continue with speech and screenshots if equation OCR is unavailable.
4. From the project folder, run:

   ```powershell
   .\.venv\Scripts\python.exe -m src.pipeline.orchestrator "data\videos\Vid-Lec-1.mp4"
   ```

The terminal shows each processing stage and the final Markdown path. Each run keeps its input, intermediate artifacts, and notes under a separate `outputs/jobs/` folder. Keep that folder together so the Markdown's screenshot links can resolve.
