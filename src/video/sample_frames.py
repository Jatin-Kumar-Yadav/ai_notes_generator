
import cv2
import os
from pathlib import Path

# ==========================================
# Configuration
# ==========================================

VIDEO_DIR = Path("data/videos")
OUTPUT_ROOT = Path("outputs/sampled_frames")

SAMPLE_INTERVAL = 0.5

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov"}

OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)


# ==========================================
# Process individual video
# ==========================================

def sample_video(video_path):

    video_name = video_path.stem

    output_folder = OUTPUT_ROOT / video_name
    output_folder.mkdir(parents=True, exist_ok=True)

    video = cv2.VideoCapture(str(video_path))

    if not video.isOpened():
        print(f"Error opening: {video_path.name}")
        return

    fps = video.get(cv2.CAP_PROP_FPS)
    total_frames = int(video.get(cv2.CAP_PROP_FRAME_COUNT))

    if fps <= 0:
        print(f"Invalid FPS: {video_path.name}")
        video.release()
        return

    duration = total_frames / fps

    frame_interval = max(
        1, round(fps * SAMPLE_INTERVAL)
    )
    progress = None
    if os.getenv("LECTURE_WORKSPACE"):
        from src.pipeline.progress import frame_progress

        progress = frame_progress(
            "Sampled frames", (total_frames + frame_interval - 1) // frame_interval,
            video_seconds=round(duration, 2),
            width=int(video.get(cv2.CAP_PROP_FRAME_WIDTH)),
            height=int(video.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        )
        progress(0)

    print(f"\nProcessing: {video_path.name}")
    print(f"FPS: {fps}")
    print(f"Total frames: {total_frames}")
    print(f"Duration: {duration:.2f}s")
    print(f"Sampling interval: {SAMPLE_INTERVAL}s")

    frame_number = 0
    saved_frames = 0

    while True:

        success, frame = video.read()

        if not success:
            break

        if frame_number % frame_interval == 0:

            timestamp = frame_number / fps

            filename = (
                f"sample_{saved_frames:04d}_"
                f"{timestamp:.2f}s.jpg"
            )

            output_path = output_folder / filename

            if cv2.imwrite(str(output_path), frame):
                saved_frames += 1
                if progress:
                    progress(saved_frames)

        frame_number += 1

    video.release()

    print(f"Frames saved: {saved_frames}")
    print(f"Output: {output_folder}")


# ==========================================
# Main
# ==========================================

def main():

    if not VIDEO_DIR.exists():
        print(f"Video directory not found: {VIDEO_DIR}")
        return

    video_files = sorted(
        path for path in VIDEO_DIR.iterdir()
        if path.is_file()
        and path.suffix.lower() in VIDEO_EXTENSIONS
    )

    if not video_files:
        print("No videos found.")
        return

    print(f"Found {len(video_files)} videos.")

    for video_path in video_files:
        sample_video(video_path)

    print("\nSampling complete!")


if __name__ == "__main__":
    main()
