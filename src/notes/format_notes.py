
import json
import os
import re
from pathlib import Path

if __package__:
    from .markdown import normalize_display_math
else:
    from markdown import normalize_display_math


# ============================================================
# PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

WORKSPACE = Path(os.environ.get("LECTURE_WORKSPACE", PROJECT_ROOT))
GENERATED_DIR = WORKSPACE / "outputs/generated_notes"
FUSION_DIR = WORKSPACE / "outputs/fusion"
FINAL_DIR = WORKSPACE / "outputs/final_notes"

FINAL_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# SETTINGS
# ============================================================

MAX_TIME_DIFFERENCE = 20.0

# Avoid inserting the same keyframe repeatedly.
MIN_IMAGE_GAP = 15.0


# ============================================================
# CLEAN MARKDOWN
# ============================================================

def clean_markdown(text):

    text = re.sub(r"\\([#*>\-])", r"\1", text)

    text = text.replace("&nbsp;", " ")
    text = text.replace("&#x20;", " ")

    text = re.sub(r"\n{4,}", "\n\n\n", text)

    return text.strip() + "\n"


# ============================================================
# LOAD KEYFRAME INFORMATION
# ============================================================

def load_keyframes(video_name):

    fusion_path = FUSION_DIR / f"{video_name}.json"

    with fusion_path.open("r", encoding="utf-8") as file:
        records = json.load(file)

    keyframes = []

    for record in records:

        image_path = WORKSPACE / record["keyframe"]

        if image_path.exists():

            keyframes.append({
                "timestamp": float(record["timestamp"]),
                "path": image_path
            })

    return sorted(
        keyframes,
        key=lambda item: item["timestamp"]
    )


# ============================================================
# EXTRACT TIMESTAMP RANGE
# ============================================================

def extract_timestamp_range(line):
    timestamp = r"(?:\d+(?:\.\d+)?s|\d+:[0-5]\d(?:\.\d+)?)"
    match = re.search(
        rf"\[({timestamp})\s*[-–]\s*({timestamp})\]",
        line
    )
    if not match:
        return None

    def seconds(value):
        if value.endswith("s"):
            return float(value[:-1])
        minutes, remainder = value.split(":")
        return int(minutes) * 60 + float(remainder)

    start, end = map(seconds, match.groups())
    return (start, end) if start <= end else None


# ============================================================
# SELECT NEAREST KEYFRAME
# ============================================================

def find_best_keyframe(
    start_time,
    end_time,
    keyframes,
    used_timestamps
):

    midpoint = (start_time + end_time) / 2

    candidates = []

    for frame in keyframes:

        timestamp = frame["timestamp"]

        if timestamp in used_timestamps:
            continue

        # Prefer frames inside the timestamp range.
        if start_time <= timestamp <= end_time:
            distance = 0
        else:
            distance = min(
                abs(timestamp - start_time),
                abs(timestamp - end_time)
            )

        if distance <= MAX_TIME_DIFFERENCE:

            # Avoid near-identical images.
            too_close = any(
                abs(timestamp - used) < MIN_IMAGE_GAP
                for used in used_timestamps
            )

            if not too_close:

                candidates.append(
                    (distance, abs(timestamp - midpoint), frame)
                )

    if not candidates:
        return None

    candidates.sort(
        key=lambda item: (item[0], item[1])
    )

    return candidates[0][2]


# ============================================================
# FORMAT ONE VIDEO
# ============================================================

def format_video(markdown_path):

    video_name = markdown_path.stem

    print(f"\nFormatting: {video_name}")

    text = markdown_path.read_text(
        encoding="utf-8"
    )

    text = clean_markdown(text)

    keyframes = load_keyframes(video_name)

    used_timestamps = set()

    output_lines = []

    # Avoid processing timestamp strings inside
    # fenced code blocks.
    inside_code_block = False

    for line in text.splitlines():

        if line.strip().startswith("```"):
            inside_code_block = not inside_code_block

        output_lines.append(line)

        if inside_code_block:
            continue

        # Only add images after Markdown headings.
        if not re.match(r"^#{2,4}\s+", line):
            continue

        time_range = extract_timestamp_range(line)

        if time_range is None:
            continue

        start_time, end_time = time_range

        frame = find_best_keyframe(
            start_time,
            end_time,
            keyframes,
            used_timestamps
        )

        if frame is None:
            continue

        timestamp = frame["timestamp"]

        # Paths must be relative to the final Markdown.
        relative_path = (
            Path("..")
            / "detected_keyframes"
            / video_name
            / frame["path"].name
        )

        output_lines.extend([
            "",
            f"![Original lecture board at {timestamp:.2f}s]"
            f"({relative_path.as_posix()})",
            "",
            f"*Original lecture keyframe — {timestamp:.2f}s*",
            ""
        ])

        used_timestamps.add(timestamp)

    final_text = normalize_display_math("\n".join(output_lines).strip() + "\n")

    output_path = FINAL_DIR / f"{video_name}.md"

    output_path.write_text(
        final_text,
        encoding="utf-8"
    )

    print(f"Saved: {output_path}")
    print(f"Available keyframes: {len(keyframes)}")
    print(f"Embedded images: {len(used_timestamps)}")


# ============================================================
# MAIN
# ============================================================

def main():

    markdown_files = sorted(
        GENERATED_DIR.glob("*.md")
    )

    if not markdown_files:
        print("No generated Markdown files found.")
        return

    for markdown_path in markdown_files:

        try:
            format_video(markdown_path)

        except Exception as error:
            print(
                f"Error processing {markdown_path.name}: "
                f"{error}"
            )

    print("\nFormatting complete!")


if __name__ == "__main__":
    main()
