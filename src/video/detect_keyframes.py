
import cv2
import os
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

# ==========================================
# Configuration
# ==========================================

FRAMES_ROOT = Path("outputs/sampled_frames")
OUTPUT_ROOT = Path("outputs/detected_keyframes")
PLOT_ROOT = Path("outputs/keyframe_plots")

BRIGHTNESS_THRESHOLD = 40
LOOKBACK_SECONDS = 5.0
SAMPLE_INTERVAL = 0.5
CONTENT_CHANGE_THRESHOLD = 0.15
MIN_KEYFRAME_GAP = 5.0
BOTTOM_CROP_RATIO = 0.18

OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
PLOT_ROOT.mkdir(parents=True, exist_ok=True)


# ==========================================
# Process one video's sampled frames
# ==========================================

def detect_keyframes(video_folder):

    video_name = video_folder.name

    output_folder = OUTPUT_ROOT / video_name
    output_folder.mkdir(parents=True, exist_ok=True)

    frame_files = sorted(
        video_folder.glob("*.jpg"),
        key=lambda p: float(
            p.stem.split("_")[-1].replace("s", "")
        )
    )

    print(f"\nProcessing: {video_name}")
    print(f"Total sampled frames: {len(frame_files)}")

    if not frame_files:
        return

    timestamps = []
    ink_ratios = []
    valid_frames = []

    # ======================================
    # Calculate ink/content ratio
    # ======================================

    progress = None
    if os.getenv("LECTURE_WORKSPACE"):
        from src.pipeline.progress import frame_progress

        progress = frame_progress("Sampled frames checked for changes", len(frame_files))
        progress(0)
    for index, frame_path in enumerate(frame_files, 1):

        frame = cv2.imread(str(frame_path))

        if frame is None:
            if progress:
                progress(index)
            continue

        height, width = frame.shape[:2]

        crop_height = int(
            height * (1 - BOTTOM_CROP_RATIO)
        )

        frame = frame[:crop_height, :]

        gray = cv2.cvtColor(
            frame, cv2.COLOR_BGR2GRAY
        )

        gray = cv2.resize(gray, (320, 180))

        ink_mask = gray > BRIGHTNESS_THRESHOLD
        ink_ratio = np.mean(ink_mask) * 100
        if progress:
            progress(index)

        timestamp = float(
            frame_path.stem.split("_")[-1].replace("s", "")
        )

        timestamps.append(timestamp)
        ink_ratios.append(ink_ratio)
        valid_frames.append(frame_path)

    timestamps = np.array(timestamps)
    ink_ratios = np.array(ink_ratios)

    if len(timestamps) == 0:
        print("No valid frames found.")
        return

    # ======================================
    # Calculate content change
    # ======================================

    content_changes = np.zeros(len(ink_ratios))

    # Compare against the frame approximately
    # LOOKBACK_SECONDS earlier.
    for i in range(len(timestamps)):

        previous_indices = np.where(
            timestamps <= timestamps[i] - LOOKBACK_SECONDS
        )[0]

        if len(previous_indices) == 0:
            continue

        previous_index = previous_indices[-1]

        content_changes[i] = (
            ink_ratios[i] - ink_ratios[previous_index]
        )

    # ======================================
    # Find candidate changes
    # ======================================

    candidate_indices = [
        i for i in range(len(content_changes))
        if timestamps[i] >= LOOKBACK_SECONDS
        and content_changes[i] >= CONTENT_CHANGE_THRESHOLD
    ]

    # ======================================
    # Group nearby candidates
    # ======================================

    groups = []

    if candidate_indices:

        current_group = [candidate_indices[0]]

        for index in candidate_indices[1:]:

            previous_index = current_group[-1]

            time_difference = (
                timestamps[index] - timestamps[previous_index]
            )

            if time_difference <= 5.0:
                current_group.append(index)
            else:
                groups.append(current_group)
                current_group = [index]

        groups.append(current_group)

    # ======================================
    # Select representative frames
    # ======================================

    selected_indices = []

    for group in groups:

        best_index = max(
            group,
            key=lambda x: ink_ratios[x]
        )

        selected_indices.append(best_index)

    # ======================================
    # Apply minimum gap
    # ======================================

    final_indices = []
    last_selected_time = -999

    for index in selected_indices:

        current_time = timestamps[index]

        if current_time - last_selected_time >= MIN_KEYFRAME_GAP:

            final_indices.append(index)
            last_selected_time = current_time

    # ======================================
    # Save detected keyframes
    # ======================================

    # Clear only this video's old keyframes,
    # never another video's output.
    for old_file in output_folder.glob("keyframe_*.jpg"):
        old_file.unlink()

    print("\nDetected Keyframes")
    print("------------------")

    for count, index in enumerate(final_indices, start=1):

        source_path = valid_frames[index]
        frame = cv2.imread(str(source_path))

        if frame is None:
            continue

        timestamp = timestamps[index]

        output_filename = (
            f"keyframe_{count:03d}_{timestamp:.2f}s.jpg"
        )

        output_path = output_folder / output_filename

        cv2.imwrite(str(output_path), frame)

        print(
            f"{count:03d}. {timestamp:.2f}s"
            f" | Ink: {ink_ratios[index]:.2f}%"
            f" | Change: {content_changes[index]:.2f}%"
        )

    print(f"\nFinal keyframes: {len(final_indices)}")
    print(f"Output: {output_folder}")

    # ======================================
    # Save plot separately for each video
    # ======================================

    plt.figure(figsize=(12, 5))

    plt.plot(
        timestamps,
        ink_ratios,
        label="Written Content"
    )

    if final_indices:
        plt.scatter(
            timestamps[final_indices],
            ink_ratios[final_indices],
            label="Detected Keyframes"
        )

    plt.xlabel("Time (seconds)")
    plt.ylabel("Ink / Content (%)")
    plt.title(f"Keyframe Detection - {video_name}")
    plt.legend()
    plt.grid(True)
    plt.tight_layout()

    plot_path = PLOT_ROOT / f"{video_name}.png"

    plt.savefig(str(plot_path), dpi=150)
    plt.close()

    print(f"Plot: {plot_path}")


# ==========================================
# Main
# ==========================================

def main():

    if not FRAMES_ROOT.exists():
        print(f"Folder not found: {FRAMES_ROOT}")
        return

    video_folders = sorted(
        folder for folder in FRAMES_ROOT.iterdir()
        if folder.is_dir()
    )

    if not video_folders:
        print("No video-specific sampled frame folders found.")
        print("Update sample_frames.py first.")
        return

    print(f"Found {len(video_folders)} video folders.")

    for video_folder in video_folders:
        detect_keyframes(video_folder)

    print("\nKeyframe detection complete!")


if __name__ == "__main__":
    main()
