
import os
import subprocess
from pathlib import Path

import imageio_ffmpeg


# Project directories
PROJECT_ROOT = Path(__file__).resolve().parents[2]

WORKSPACE = Path(os.environ.get("LECTURE_WORKSPACE", PROJECT_ROOT))
VIDEO_DIR = WORKSPACE / "data" / "videos"
OUTPUT_DIR = WORKSPACE / "outputs" / "audio"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def extract_audio(video_path):
    output_path = OUTPUT_DIR / f"{video_path.stem}.wav"

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    command = [
        ffmpeg,
        "-y",
        "-i", str(video_path),
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-c:a", "pcm_s16le",
        str(output_path)
    ]

    subprocess.run(command, check=True)

    print(f"Audio extracted: {output_path}")


def main():
    videos = [
        path for path in VIDEO_DIR.glob("*")
        if path.is_file() and path.suffix.lower() in {".mp4", ".mkv", ".avi", ".mov"}
    ]

    if not videos:
        print(f"No videos found in: {VIDEO_DIR}")
        return

    for video in sorted(videos):
        extract_audio(video)


if __name__ == "__main__":
    main()
