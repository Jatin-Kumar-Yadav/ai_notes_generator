
import csv
import os
import re
from pathlib import Path

import torch
import numpy as np
from PIL import Image, ImageOps

from unimernet.common.config import Config
import unimernet.tasks as tasks
from unimernet.datasets.builders import *
from unimernet.models import *
from unimernet.processors import *
from unimernet.processors import load_processor
from unimernet.tasks import *


# ============================================================
# CONFIGURATION
# Run from the UniMERNet directory
# ============================================================

CONFIG_PATH = Path("configs/val/unimernet_tiny_local.yaml")

WORKSPACE = Path(os.environ.get("LECTURE_WORKSPACE", ".."))
INPUT_DIR = WORKSPACE / "outputs" / "math_regions"
OUTPUT_DIR = WORKSPACE / "outputs" / "math_ocr"

# Process every detected math crop.
FRAME_FILTER = None

# Keep the two variants from our previous experiment.
VARIANTS = ["original", "inverted"]

# Save progress after each image.
SAVE_AFTER_EACH_IMAGE = True

CSV_FIELDS = [
    "video",
    "image",
    "timestamp",
    "variant",
    "latex"
]


# ============================================================
# IMAGE PREPROCESSING
# ============================================================

def prepare_image(image, variant):

    image = image.convert("RGB")

    if variant == "inverted":
        image = ImageOps.invert(image)

    image = image.resize(
        (image.width * 3, image.height * 3),
        Image.Resampling.LANCZOS,
    )

    return np.array(image)


# ============================================================
# EXTRACT TIMESTAMP FROM IMAGE NAME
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
# LOAD PREVIOUS RESULTS
# ============================================================

def load_existing_results(csv_path):

    if not csv_path.exists():
        return [], set()

    results = []
    completed = set()

    with csv_path.open(
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        if not reader.fieldnames or not all(
            field in reader.fieldnames
            for field in CSV_FIELDS
        ):
            print(
                f"Existing CSV has an incompatible format: "
                f"{csv_path}"
            )
            print("Please rename it before continuing.")
            raise ValueError("Incompatible CSV format")

        for row in reader:

            results.append(row)

            completed.add((
                row["image"],
                row["variant"]
            ))

    return results, completed


# ============================================================
# SAVE RESULTS
# ============================================================

def save_results(csv_path, results):

    csv_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    # Write to a temporary file first.
    temporary_path = csv_path.with_suffix(".tmp")

    with temporary_path.open(
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=CSV_FIELDS
        )

        writer.writeheader()
        writer.writerows(results)

    temporary_path.replace(csv_path)


# ============================================================
# LOAD UNIMERNET MODEL
# ============================================================

def load_model():

    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    print("Device:", device)

    args = type("Args", (), {
        "cfg_path": str(CONFIG_PATH),
        "options": None
    })()

    config = Config(args)
    task = tasks.setup_task(config)

    model = task.build_model(config)
    model = model.to(device)
    model.eval()

    processor_config = (
        config.config.preprocess.vis_processor.eval
    )

    vis_processor = load_processor(
        processor_config.name,
        processor_config
    )

    return model, vis_processor, device


# ============================================================
# PROCESS ONE VIDEO
# ============================================================

def process_video(
    video_folder,
    model,
    vis_processor,
    device
):

    video_name = video_folder.name
    output_csv = OUTPUT_DIR / f"{video_name}.csv"

    images = sorted(
        path for path in video_folder.glob("*.jpg")
        if FRAME_FILTER is None
        or FRAME_FILTER in path.name
    )

    print("\n====================================")
    print(f"Processing video: {video_name}")
    print(f"Math crops found: {len(images)}")
    print("====================================")

    results, completed = load_existing_results(
        output_csv
    )

    print(f"Previously completed predictions: {len(completed)}")

    new_predictions = 0
    failed_predictions = 0
    progress = None
    if os.getenv("LECTURE_WORKSPACE"):
        from src.pipeline.progress import frame_progress

        progress = frame_progress("Equation crops checked", len(images), device=device.type)
        progress(0)

    for index, image_path in enumerate(images, start=1):

        pending_variants = [
            variant for variant in VARIANTS
            if (image_path.name, variant) not in completed
        ]

        if not pending_variants:
            if progress:
                progress(index)
            continue

        print(
            f"\n[{index}/{len(images)}] "
            f"{image_path.name}"
        )

        try:
            with Image.open(image_path) as file:
                source = file.convert("RGB")

        except Exception as error:
            print(f"Could not open image: {error}")
            failed_predictions += len(pending_variants)
            if progress:
                progress(index)
            continue

        timestamp = extract_timestamp(image_path.name)

        for variant in pending_variants:

            try:

                image_array = prepare_image(
                    source,
                    variant
                )

                processed = vis_processor(image_array)

                image_tensor = (
                    processed.unsqueeze(0).to(device)
                )

                with torch.inference_mode():

                    output = model.generate({
                        "image": image_tensor
                    })

                prediction = output["pred_str"][0]

                print(f"[{variant}] {prediction}")

                results.append({
                    "video": video_name,
                    "image": image_path.name,
                    "timestamp": timestamp,
                    "variant": variant,
                    "latex": prediction
                })

                completed.add((
                    image_path.name,
                    variant
                ))

                new_predictions += 1

                if SAVE_AFTER_EACH_IMAGE:
                    save_results(output_csv, results)

            except Exception as error:

                print(
                    f"OCR failed for {variant}: {error}"
                )

                failed_predictions += 1

                if device.type == "cuda":
                    torch.cuda.empty_cache()
        if progress:
            progress(index)

    save_results(output_csv, results)

    print(f"\nFinished: {video_name}")
    print(f"New predictions: {new_predictions}")
    print(f"Failed predictions: {failed_predictions}")
    print(f"Total saved predictions: {len(results)}")
    print(f"CSV: {output_csv}")


# ============================================================
# MAIN
# ============================================================

def main():

    if not CONFIG_PATH.is_file():
        raise FileNotFoundError(CONFIG_PATH)

    if not INPUT_DIR.is_dir():
        raise FileNotFoundError(INPUT_DIR)

    video_folders = sorted(
        folder for folder in INPUT_DIR.iterdir()
        if folder.is_dir()
    )

    if not video_folders:
        print("No video-specific math crop folders found.")
        return

    print(f"Found {len(video_folders)} video folders.")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # Load the model only once for all videos.
    model, vis_processor, device = load_model()

    for video_folder in video_folders:

        process_video(
            video_folder,
            model,
            vis_processor,
            device
        )

    print("\n====================================")
    print("OCR PROCESSING COMPLETE")
    print("====================================")

    print(f"Results directory: {OUTPUT_DIR.resolve()}")


if __name__ == "__main__":
    main()
