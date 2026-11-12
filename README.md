# AI Notes Generator

Generate study notes from a local lecture video by pairing timestamped speech with screenshots and recognized equations. The current workflow is designed for English math lectures.

## Open the local web app

On Windows, double-click **Launch NoteSense.cmd** in the project folder. Install Python 3.13 and Node.js first on a new PC. The first launch needs internet access to install the project packages and build the frontend. It offers to save a Gemini API key for generation features. Keep the launcher window open while using the site and press **Ctrl+C** to stop the server.

Later launches reuse the Python and browser packages already installed for the project. A frontend source edit triggers a rebuild. Package installation is only needed when the installed packages are missing or no longer match the dependency files. Clearing `outputs` does not reset the launcher's dependency checks.

To move NoteSense to another Windows PC, copy the project source with its launcher and dependency files. Let the launcher rebuild `.venv`, `frontend/node_modules`, and `frontend/dist` locally. Set a Gemini key on the new machine and keep `.env` private. To move your saved library as well, copy `outputs/jobs`, which includes the lecture files and SQLite database. Full equation OCR requires the optional UniMERNet setup below. Audio lessons use the Windows speech engine.

For a manual launch:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [NoteSense](http://127.0.0.1:8000) for the landing page or go straight to the [local workspace](http://127.0.0.1:8000/?workspace=home). Choose **New Notes** to submit a lecture. Keep the local server running while it processes. Bookmark a lecture URL to reopen it later.

Choose **YouTube video URL** for authorized video and audio processing with [yt-dlp](https://github.com/yt-dlp/yt-dlp) and the bundled FFmpeg. If you have an authorized transcript instead, choose **YouTube URL with transcript** and paste it. The app keeps the source link and notes and removes downloaded media after processing.

The browser renders math and screenshots. Choose **Print / Save PDF** to export that reading view through the browser's print dialog. **Download ZIP** packages the Markdown with its referenced screenshots. Extract the archive before opening the Markdown. **Download Markdown** saves only the editable source.

**My Notes** shows your subject folders and saved notes. Choose a subject in **New Notes**, drag a saved note onto a folder, or use **Move to subject** in the viewer. While a lecture processes, the progress display shows the current stage, available frame counts, and an estimated time when prior runs provide enough timing data.

**Practice quiz** in the viewer asks for a question count. **Study tools** includes quizzes across lectures with subject, note, and generation date filters. **Study Chat** can answer from all saved notes or from the notes you attach with **+**. **Revision plan** builds a saved checklist from selected notes. Try the example prompts in [tests/study_chat_prompts.txt](tests/study_chat_prompts.txt).

In completed notes, **Processing inspector** shows the selected keyframes alongside the nearby transcript and raw equation OCR predictions.

Open **Audio lesson** in completed notes to create a spoken recap. Gemini writes the script from the saved notes, and the Windows speech engine produces the WAV locally. You can replay or download saved audio without regenerating it.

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
