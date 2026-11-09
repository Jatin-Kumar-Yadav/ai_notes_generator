
import subprocess
from pathlib import Path

import imageio_ffmpeg


# Project directories
PROJECT_ROOT = Path(__file__).resolve().parents[2]

VIDEO_DIR = PROJECT_ROOT / "data" / "videos"
OUTPUT_DIR = PROJECT_ROOT / "outputs" / "audio"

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
    videos = []

    for extension in ("*.mp4", "*.mkv", "*.avi", "*.mov"):
        videos.extend(VIDEO_DIR.glob(extension))

    if not videos:
        print(f"No videos found in: {VIDEO_DIR}")
        return

    for video in sorted(videos):
        extract_audio(video)


if __name__ == "__main__":
    main()
