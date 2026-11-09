
import csv
import re
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps

from unimernet.common.config import Config
import unimernet.tasks as tasks
from unimernet.datasets.builders import *
from unimernet.models import *
from unimernet.processors import *
from unimernet.processors import load_processor


# Paths are relative to the UniMERNet folder.
CONFIG_PATH = Path("./configs/val/unimernet_tiny_local.yaml")
IMAGE_DIR = Path("../outputs/math_regions")
OUTPUT_CSV = Path("../outputs/unimernet_batch_results.csv")


def extract_timestamp(filename):
    """Extract the timestamp from a keyframe region filename."""
    match = re.search(r"keyframe_\d+_(\d+(?:\.\d+)?)s_region_", filename)
    return match.group(1) if match else ""


def load_model(device):
    print("\nLoading UniMERNet Tiny...")

    args = type(
        "Args",
        (),
        {"cfg_path": str(CONFIG_PATH), "options": None},
    )()

    config = Config(args)
    task = tasks.setup_task(config)
    model = task.build_model(config)
    model = model.to(device)
    model.eval()

    processor_config = config.config.preprocess.vis_processor.eval
    processor = load_processor(
        processor_config.name,
        processor_config,
    )

    print("Model and processor loaded successfully.")
    return model, processor


def predict(model, processor, image, device):
    """Recognize one complete equation image."""
    image_array = np.array(image.convert("RGB"))
    processed_image = processor(image_array)

    if processed_image is None:
        raise ValueError("Image processor returned None.")

    image_tensor = processed_image.unsqueeze(0).to(device)

    with torch.inference_mode():
        output = model.generate({"image": image_tensor})

    return output["pred_str"][0]


def main():
    if not CONFIG_PATH.is_file():
        print(f"Config not found: {CONFIG_PATH.resolve()}")
        sys.exit(1)

    if not IMAGE_DIR.is_dir():
        print(f"Math-region folder not found: {IMAGE_DIR.resolve()}")
        sys.exit(1)

    # Process only the detected math-region images.
    image_paths = sorted(IMAGE_DIR.glob("keyframe_*_region_*.jpg"))

    if not image_paths:
        print(f"No matching math-region images found in {IMAGE_DIR.resolve()}")
        print("Check the folder and image filenames.")
        sys.exit(1)

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")

    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")

    model, processor = load_model(device)

    # Start a fresh results file for this run.
    headers = [
        "image",
        "timestamp_seconds",
        "preprocessing",
        "predicted_latex",
        "status",
        "error",
    ]

    total = len(image_paths)
    successful = 0
    failed = 0

    with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=headers)
        writer.writeheader()
        csv_file.flush()

        for index, image_path in enumerate(image_paths, start=1):
            timestamp = extract_timestamp(image_path.name)

            print(f"\n[{index}/{total}] {image_path.name}")

            try:
                with Image.open(image_path) as source:
                    original = source.convert("RGB")

                variants = [
                    ("original", original),
                    ("inverted", ImageOps.invert(original)),
                ]

                for variant_name, candidate in variants:
                    print(f"  Testing: {variant_name}")

                    try:
                        prediction = predict(
                            model,
                            processor,
                            candidate,
                            device,
                        )

                        writer.writerow({
                            "image": image_path.name,
                            "timestamp_seconds": timestamp,
                            "preprocessing": variant_name,
                            "predicted_latex": prediction,
                            "status": "success",
                            "error": "",
                        })

                        successful += 1
                        print(f"  LaTeX: {prediction}")

                    except Exception as error:
                        writer.writerow({
                            "image": image_path.name,
                            "timestamp_seconds": timestamp,
                            "preprocessing": variant_name,
                            "predicted_latex": "",
                            "status": "failed",
                            "error": str(error),
                        })

                        failed += 1
                        print(f"  Failed: {error}")

                    # Save results after every variant.
                    csv_file.flush()

            except Exception as error:
                # Record an image-level failure for both variants.
                for variant_name in ("original", "inverted"):
                    writer.writerow({
                        "image": image_path.name,
                        "timestamp_seconds": timestamp,
                        "preprocessing": variant_name,
                        "predicted_latex": "",
                        "status": "failed",
                        "error": str(error),
                    })
                    failed += 1

                csv_file.flush()
                print(f"  Could not open image: {error}")

    print("\n========== BATCH COMPLETE ==========")
    print(f"Images found: {total}")
    print(f"Successful predictions: {successful}")
    print(f"Failed predictions: {failed}")
    print(f"Results saved to: {OUTPUT_CSV.resolve()}")


if __name__ == "__main__":
    main()
