
import cv2
from pathlib import Path

# --------------------------------
# Configuration
# --------------------------------

VIDEO_DIR = Path("data/videos")
OUTPUT_DIR = Path("outputs/keyframes")

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov"}

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------
# Process one video
# --------------------------------

def extract_frames(video_path):

    video_name = video_path.stem

    output_folder = OUTPUT_DIR / video_name
    output_folder.mkdir(parents=True, exist_ok=True)

    video = cv2.VideoCapture(str(video_path))

    if not video.isOpened():
        print(f"Error: Could not open {video_path.name}")
        return

    fps = video.get(cv2.CAP_PROP_FPS)
    total_frames = int(video.get(cv2.CAP_PROP_FRAME_COUNT))

    if fps <= 0:
        print(f"Invalid FPS: {video_path.name}")
        video.release()
        return

    duration = total_frames / fps

    print(f"\nProcessing: {video_path.name}")
    print(f"FPS: {fps}")
    print(f"Total frames: {total_frames}")
    print(f"Duration: {duration:.2f} seconds")

    # Approximately one frame per second.
    interval = max(1, round(fps))

    frame_number = 0
    saved_frames = 0

    while True:

        success, frame = video.read()

        if not success:
            break

        if frame_number % interval == 0:

            timestamp = frame_number / fps

            filename = (
                f"frame_{saved_frames:04d}_"
                f"{timestamp:.2f}s.jpg"
            )

            output_path = output_folder / filename

            if cv2.imwrite(str(output_path), frame):
                saved_frames += 1

        frame_number += 1

    video.release()

    print(f"Frames saved: {saved_frames}")
    print(f"Output: {output_folder}")


# --------------------------------
# Main
# --------------------------------

def main():

    videos = sorted(
        path for path in VIDEO_DIR.iterdir()
        if path.is_file()
        and path.suffix.lower() in VIDEO_EXTENSIONS
    ) if VIDEO_DIR.exists() else []

    if not videos:
        print(f"No videos found in {VIDEO_DIR}")
        return

    print(f"Found {len(videos)} videos.")

    for video_path in videos:
        extract_frames(video_path)

    print("\nFrame extraction complete!")


if __name__ == "__main__":
    main()
