"""Run the existing lecture-processing scripts for one local video."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4


PROJECT_ROOT = Path(__file__).resolve().parents[2]
UNIMERNET_DIR = PROJECT_ROOT / "UniMERNet"
JOBS_DIR = PROJECT_ROOT / "outputs" / "jobs"
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov"}
DEFAULT_OCR_PYTHON = PROJECT_ROOT / ".venv_unimernet" / (
    "Scripts/python.exe" if os.name == "nt" else "bin/python"
)


def run_pipeline(video, ocr_python=DEFAULT_OCR_PYTHON, *, workspace=None, on_stage=None, on_warning=None):
    video = Path(video).resolve()
    if not video.is_file() or video.suffix.lower() not in VIDEO_EXTENSIONS:
        raise ValueError("Choose an existing MP4, MKV, AVI, or MOV video.")

    workspace = (workspace or JOBS_DIR / uuid4().hex).resolve()
    input_dir = workspace / "data" / "videos"
    # Keep a predictable internal filename for scripts and artifact paths.
    staged_video = input_dir / f"lecture{video.suffix.lower()}"
    if video != staged_video:
        input_dir.mkdir(parents=True)
        partial = staged_video.with_suffix(".part")
        try:
            shutil.copyfile(video, partial)
            partial.replace(staged_video)
        finally:
            partial.unlink(missing_ok=True)
    outputs = workspace / "outputs"
    environment = {
        **os.environ, "LECTURE_WORKSPACE": str(workspace), "MPLBACKEND": "Agg",
        "PYTHONPATH": os.pathsep.join(filter(None, (str(PROJECT_ROOT), os.getenv("PYTHONPATH")))),
    }
    print(f"Run folder: {workspace}", flush=True)

    def run_stage(label, script, expected=None, *, ocr=False):
        if on_stage is not None:
            on_stage(label)
        print(f"\n{label}", flush=True)
        root = UNIMERNET_DIR if ocr else PROJECT_ROOT
        python = ocr_python if ocr else sys.executable
        try:
            subprocess.run(
                [str(python), "-u", str(root / script)],
                cwd=UNIMERNET_DIR if ocr else workspace,
                env=environment,
                check=True,
            )
        except (OSError, subprocess.CalledProcessError) as error:
            raise RuntimeError(f"{label} failed. See output above. Run folder: {workspace}") from error

        if expected is not None and not expected.is_file():
            raise RuntimeError(f"{label} did not produce {expected.name}. Run folder: {workspace}")

    run_stage("Extracting audio", "src/audio/extract_audio.py", outputs / "audio" / "lecture.wav")
    run_stage(
        "Transcribing speech",
        "src/audio/transcribe_audio.py",
        outputs / "transcripts" / "lecture.json",
    )
    run_stage("Sampling video frames", "src/video/sample_frames.py")
    if not any((outputs / "sampled_frames" / "lecture").glob("*.jpg")):
        raise RuntimeError(f"No video frames could be read. Run folder: {workspace}")

    run_stage("Detecting keyframes", "src/video/detect_keyframes.py")
    run_stage("Detecting math regions", "src/ocr/detect_math_regions.py")
    if any((outputs / "math_regions" / "lecture").glob("*.jpg")):
        try:
            run_stage("Recognizing equations", "predict_batch.py", ocr=True)
        except RuntimeError as error:
            print(f"Warning: {error} Continuing with available lecture evidence.", flush=True)
            if on_warning is not None:
                on_warning("Equation OCR could not finish. Processing continued with available evidence.")
    else:
        print("No math crops found. Continuing with available lecture evidence.", flush=True)
        if on_warning is not None:
            on_warning("No equation regions were detected. Equation OCR was skipped.")

    run_stage("Aligning speech and visuals", "src/fusion/align_multimodal.py",
              outputs / "fusion" / "lecture.json")
    run_stage("Generating notes", "src/notes/generate_notes.py",
              outputs / "generated_notes" / "lecture.md")
    final_notes = outputs / "final_notes" / "lecture.md"
    run_stage("Formatting notes", "src/notes/format_notes.py", final_notes)
    return final_notes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Local MP4, MKV, AVI, or MOV file")
    parser.add_argument("--ocr-python", type=Path, default=DEFAULT_OCR_PYTHON,
                        help="Python executable for the UniMERNet environment")
    args = parser.parse_args()
    try:
        notes = run_pipeline(args.video, args.ocr_python.resolve())
    except (ValueError, RuntimeError, OSError) as error:
        parser.exit(1, f"{error}\n")
    print(f"\nNotes ready: {notes}")


if __name__ == "__main__":
    main()
