
import cv2
import os
import numpy as np
from pathlib import Path


# ============================================================
# PATHS
# Run from the project root:
# python src/ocr/detect_math_regions.py
# ============================================================

INPUT_DIR = Path("outputs/detected_keyframes")
OUTPUT_DIR = Path("outputs/math_regions")
PARENT_DIR = Path("outputs/math_parent_regions")
DEBUG_DIR = Path("outputs/math_regions_debug")

for directory in (OUTPUT_DIR, PARENT_DIR, DEBUG_DIR):
    directory.mkdir(parents=True, exist_ok=True)


# ============================================================
# SETTINGS
# ============================================================

TOP_CROP_RATIO = 0.18
BRIGHT_THRESHOLD = 150

MIN_PIXELS_PER_ROW = 8
LINE_GAP = 8
PARENT_GAP = 65
HORIZONTAL_SPLIT_GAP = 35

PADDING_X = 25
PADDING_TOP = 30
PADDING_BOTTOM = 30

MIN_CROP_WIDTH = 35
MIN_CROP_HEIGHT = 15

MIN_INK_PIXELS = 45
MIN_INK_DENSITY = 0.008

MAX_PARENT_HEIGHT_RATIO = 0.95


# ============================================================
# DETECT HANDWRITING
# ============================================================

def detect_ink(board):
    """Detect bright handwriting on a dark board."""

    gray = cv2.cvtColor(board, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)

    _, binary = cv2.threshold(
        gray,
        BRIGHT_THRESHOLD,
        255,
        cv2.THRESH_BINARY
    )

    return binary


# ============================================================
# HORIZONTAL PROJECTION
# ============================================================

def get_row_bands(binary):
    """Find rows containing enough bright pixels."""

    row_counts = np.count_nonzero(binary, axis=1)
    occupied_rows = row_counts >= MIN_PIXELS_PER_ROW

    bands = []
    start = None

    for y, occupied in enumerate(occupied_rows):

        if occupied and start is None:
            start = y

        elif not occupied and start is not None:
            bands.append((start, y - 1))
            start = None

    if start is not None:
        bands.append((start, len(occupied_rows) - 1))

    return bands


def merge_vertical_bands(bands, max_gap):
    """Merge vertically adjacent bands."""

    if not bands:
        return []

    bands = sorted(bands)
    merged = [list(bands[0])]

    for start, end in bands[1:]:

        previous = merged[-1]
        gap = start - previous[1] - 1

        if gap <= max_gap:
            previous[1] = max(previous[1], end)
        else:
            merged.append([start, end])

    return [
        (start, end)
        for start, end in merged
    ]


# ============================================================
# SPLIT HORIZONTAL BANDS
# ============================================================

def split_band_horizontally(
    binary,
    y1,
    y2,
    min_gap=HORIZONTAL_SPLIT_GAP
):
    """
    Split a band at large empty horizontal gaps.

    Returns boxes as (x1, y1, x2, y2),
    with exclusive x2/y2.
    """

    section = binary[y1:y2 + 1, :]

    if section.size == 0:
        return []

    column_counts = np.count_nonzero(section, axis=0)
    occupied = column_counts > 0

    spans = []
    start = None

    for x, has_ink in enumerate(occupied):

        if has_ink and start is None:
            start = x

        elif not has_ink and start is not None:
            spans.append([start, x - 1])
            start = None

    if start is not None:
        spans.append([start, len(occupied) - 1])

    if not spans:
        return []

    merged = [spans[0]]

    for start, end in spans[1:]:

        previous = merged[-1]
        gap = start - previous[1] - 1

        if gap <= min_gap:
            previous[1] = end
        else:
            merged.append([start, end])

    return [
        (x1, y1, x2 + 1, y2 + 1)
        for x1, x2 in merged
    ]


# ============================================================
# CROP AND FILTER UTILITIES
# ============================================================

def crop_with_padding(image, x1, y1, x2, y2):
    """Crop safely and add padding."""

    height, width = image.shape[:2]

    x1 = max(0, int(x1) - PADDING_X)
    y1 = max(0, int(y1) - PADDING_TOP)
    x2 = min(width, int(x2) + PADDING_X)
    y2 = min(height, int(y2) + PADDING_BOTTOM)

    return image[y1:y2, x1:x2], (x1, y1, x2, y2)


def find_horizontal_bounds(binary, y1, y2):
    """Find the left and right ink boundaries."""

    section = binary[y1:y2 + 1, :]

    if section.size == 0:
        return None

    column_counts = np.count_nonzero(section, axis=0)
    occupied_columns = np.where(column_counts > 0)[0]

    if len(occupied_columns) == 0:
        return None

    return (
        int(occupied_columns[0]),
        int(occupied_columns[-1]) + 1
    )


def is_valid_candidate(binary, x1, y1, x2, y2):
    """Reject small or extremely sparse detections."""

    x1 = max(0, int(x1))
    y1 = max(0, int(y1))
    x2 = min(binary.shape[1], int(x2))
    y2 = min(binary.shape[0], int(y2))

    if x2 <= x1 or y2 <= y1:
        return False

    width = x2 - x1
    height = y2 - y1

    if width < MIN_CROP_WIDTH or height < MIN_CROP_HEIGHT:
        return False

    ink_pixels = cv2.countNonZero(
        binary[y1:y2, x1:x2]
    )

    density = ink_pixels / float(width * height)

    return (
        ink_pixels >= MIN_INK_PIXELS
        and density >= MIN_INK_DENSITY
    )


# ============================================================
# PROCESS ONE KEYFRAME
# ============================================================

def process_frame(frame_path, video_name):

    # Create video-specific output directories
    line_output_dir = OUTPUT_DIR / video_name
    parent_output_dir = PARENT_DIR / video_name
    debug_output_dir = DEBUG_DIR / video_name

    for directory in (
        line_output_dir,
        parent_output_dir,
        debug_output_dir
    ):
        directory.mkdir(parents=True, exist_ok=True)

    image = cv2.imread(str(frame_path))

    if image is None:
        print(f"Could not read: {frame_path}")
        return

    height, width = image.shape[:2]
    top_crop = int(height * TOP_CROP_RATIO)

    board = image[top_crop:, :]
    binary = detect_ink(board)

    frame_name = frame_path.stem

    # Find horizontal bands and group them
    raw_bands = get_row_bands(binary)

    line_bands = merge_vertical_bands(
        raw_bands,
        LINE_GAP
    )

    parent_bands = merge_vertical_bands(
        line_bands,
        PARENT_GAP
    )

    debug = image.copy()

    # Blue line marks the printed-question boundary
    cv2.line(
        debug,
        (0, top_crop),
        (width, top_crop),
        (255, 0, 0),
        2
    )

    # ========================================================
    # SAVE PARENT WORKING AREAS
    # ========================================================

    parent_count = 0

    for start, end in parent_bands:

        band_height = end - start + 1

        if (
            band_height
            > board.shape[0] * MAX_PARENT_HEIGHT_RATIO
        ):
            print(
                f"Skipping oversized parent band in {frame_name}: "
                f"height={band_height}, "
                f"board_height={board.shape[0]}"
            )
            continue

        bounds = find_horizontal_bounds(
            binary,
            start,
            end
        )

        if bounds is None:
            continue

        x1, x2 = bounds

        if not is_valid_candidate(
            binary,
            x1,
            start,
            x2,
            end + 1
        ):
            continue

        original_y1 = start + top_crop
        original_y2 = end + top_crop + 1

        crop, coords = crop_with_padding(
            image,
            x1,
            original_y1,
            x2,
            original_y2
        )

        if crop.size == 0:
            continue

        parent_count += 1

        output_path = (
            parent_output_dir
            / f"{frame_name}_parent_{parent_count:02d}.jpg"
        )

        if not cv2.imwrite(str(output_path), crop):
            print(f"Could not save: {output_path}")
            continue

        px1, py1, px2, py2 = coords

        cv2.rectangle(
            debug,
            (px1, py1),
            (px2 - 1, py2 - 1),
            (255, 0, 0),
            2
        )

    # ========================================================
    # SAVE SMALLER EXPRESSION CROPS
    # ========================================================

    line_count = 0

    for start, end in line_bands:

        boxes = split_band_horizontally(
            binary,
            start,
            end,
            HORIZONTAL_SPLIT_GAP
        )

        for x1, y1, x2, y2 in boxes:

            if not is_valid_candidate(
                binary,
                x1,
                y1,
                x2,
                y2
            ):
                continue

            original_y1 = y1 + top_crop
            original_y2 = y2 + top_crop

            crop, coords = crop_with_padding(
                image,
                x1,
                original_y1,
                x2,
                original_y2
            )

            if crop.size == 0:
                continue

            line_count += 1

            output_path = (
                line_output_dir
                / f"{frame_name}_line_{line_count:02d}.jpg"
            )

            if not cv2.imwrite(str(output_path), crop):
                print(f"Could not save: {output_path}")
                continue

            lx1, ly1, lx2, ly2 = coords

            cv2.rectangle(
                debug,
                (lx1, ly1),
                (lx2 - 1, ly2 - 1),
                (0, 255, 0),
                2
            )

            cv2.putText(
                debug,
                str(line_count),
                (lx1, max(20, ly1 - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )

    # ========================================================
    # SAVE DEBUG IMAGE
    # ========================================================

    debug_path = (
        debug_output_dir
        / f"{frame_name}_debug.jpg"
    )

    cv2.imwrite(str(debug_path), debug)

    print(
        f"{frame_path.name}: "
        f"{parent_count} parent areas, "
        f"{line_count} line crops"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    if not INPUT_DIR.exists():
        print(f"Input directory not found: {INPUT_DIR}")
        return

    video_folders = sorted(
        folder for folder in INPUT_DIR.iterdir()
        if folder.is_dir()
    )

    if not video_folders:
        print("No video-specific keyframe folders found.")
        return

    print(f"Found {len(video_folders)} video folders.")

    total_frames = 0

    for video_folder in video_folders:

        video_name = video_folder.name

        frames = sorted(
            video_folder.glob("*.jpg")
        )

        print(f"\nProcessing: {video_name}")
        print(f"Keyframes found: {len(frames)}")
        print("------------------------------")

        progress = None
        if os.getenv("LECTURE_WORKSPACE"):
            from src.pipeline.progress import frame_progress

            progress = frame_progress("Keyframes checked for equations", len(frames))
            progress(0)
        for index, frame in enumerate(frames, 1):
            process_frame(frame, video_name)
            if progress:
                progress(index)

        total_frames += len(frames)

    print("\n================================")
    print("Math Region Detection Complete")
    print("================================")

    print(f"Total keyframes processed: {total_frames}")

    print(f"\nLine crops: {OUTPUT_DIR}")
    print(f"Parent crops: {PARENT_DIR}")
    print(f"Debug images: {DEBUG_DIR}")

    print(
        "\nBlue boxes = parent areas; "
        "green boxes = smaller crops."
    )


if __name__ == "__main__":
    main()
