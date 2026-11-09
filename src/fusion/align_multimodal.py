
import csv
import json
import re
from pathlib import Path


# ============================================================
# PATHS
# Run from project root
# ============================================================

TRANSCRIPT_DIR = Path("outputs/transcripts")
OCR_DIR = Path("outputs/math_ocr")
KEYFRAME_DIR = Path("outputs/detected_keyframes")
OUTPUT_DIR = Path("outputs/fusion")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Collect transcript segments around each keyframe
BEFORE_SECONDS = 15
AFTER_SECONDS = 10


# ============================================================
# EXTRACT TIMESTAMP
# ============================================================

def extract_timestamp(filename):

    match = re.search(
        r"keyframe_\d+_(\d+(?:\.\d+)?)s",
        filename
    )

    if match:
        return float(match.group(1))

    return None


# ============================================================
# LOAD TRANSCRIPT
# ============================================================

def load_transcript(video_name):

    path = TRANSCRIPT_DIR / f"{video_name}.json"

    if not path.exists():
        print(f"Missing transcript: {path}")
        return None

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    # Supports a list of segments or
    # a dictionary containing "segments".
    if isinstance(data, dict):
        segments = data.get("segments", [])
    elif isinstance(data, list):
        segments = data
    else:
        raise ValueError(
            f"Unsupported transcript format: {path}"
        )

    return segments


# ============================================================
# LOAD OCR
# ============================================================

def load_ocr(video_name):

    path = OCR_DIR / f"{video_name}.csv"

    if not path.exists():
        print(f"Missing OCR file: {path}")
        return None

    grouped = {}

    with path.open(
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:

            image_name = row["image"]

            # Example:
            # keyframe_001_16.00s_line_01.jpg
            # -> keyframe_001_16.00s
            match = re.match(
                r"(keyframe_\d+_[\d.]+s)_line_\d+",
                image_name
            )

            if not match:
                continue

            frame_id = match.group(1)

            grouped.setdefault(frame_id, []).append({
                "image": image_name,
                "variant": row["variant"],
                "latex": row["latex"]
            })

    return grouped


# ============================================================
# MATCH TRANSCRIPT BY TIME
# ============================================================

def get_transcript_window(segments, timestamp):

    start_time = max(
        0,
        timestamp - BEFORE_SECONDS
    )

    end_time = timestamp + AFTER_SECONDS

    matched = []

    for segment in segments:

        start = float(segment["start"])
        end = float(segment["end"])

        # Include any segment overlapping our window.
        if end >= start_time and start <= end_time:

            matched.append({
                "start": start,
                "end": end,
                "text": segment["text"].strip()
            })

    return matched


# ============================================================
# PROCESS ONE VIDEO
# ============================================================

def process_video(video_folder):

    video_name = video_folder.name

    print(f"\nProcessing: {video_name}")

    segments = load_transcript(video_name)
    ocr_data = load_ocr(video_name)

    if segments is None:
        print("Skipping due to missing transcript.")
        return

    ocr_data = ocr_data or {}

    keyframes = sorted(
        video_folder.glob("*.jpg"),
        key=lambda path: (
            extract_timestamp(path.name)
            if extract_timestamp(path.name) is not None
            else float("inf")
        )
    )

    fusion_records = []

    for keyframe in keyframes:

        timestamp = extract_timestamp(keyframe.name)

        if timestamp is None:
            continue

        frame_id = keyframe.stem

        transcript = get_transcript_window(
            segments,
            timestamp
        )

        ocr_predictions = ocr_data.get(
            frame_id,
            []
        )

        record = {
            "video": video_name,
            "timestamp": timestamp,
            "keyframe": keyframe.as_posix(),
            "transcript": transcript,
            "ocr_predictions": ocr_predictions
        }

        fusion_records.append(record)

        print(
            f"{timestamp:7.2f}s | "
            f"Transcript: {len(transcript):2d} segments | "
            f"OCR: {len(ocr_predictions):3d} predictions"
        )

    output_path = OUTPUT_DIR / f"{video_name}.json"

    with output_path.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            fusion_records,
            file,
            indent=2,
            ensure_ascii=False
        )

    print(f"Saved: {output_path}")
    print(f"Fusion records: {len(fusion_records)}")


# ============================================================
# MAIN
# ============================================================

def main():

    if not KEYFRAME_DIR.exists():
        print("Keyframe directory not found.")
        return

    video_folders = sorted(
        folder for folder in KEYFRAME_DIR.iterdir()
        if folder.is_dir()
    )

    if not video_folders:
        print("No video folders found.")
        return

    print(f"Found {len(video_folders)} videos.")

    for video_folder in video_folders:
        process_video(video_folder)

    print("\nMultimodal alignment complete!")


if __name__ == "__main__":
    main()
