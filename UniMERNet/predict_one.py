
import os
import re
import torch
import numpy as np
import cv2

from PIL import Image, ImageOps, ImageEnhance
from unimernet.common.config import Config
import unimernet.tasks as tasks
from unimernet.datasets.builders import *
from unimernet.models import *
from unimernet.processors import *
from unimernet.processors import load_processor
from unimernet.tasks import *

CONFIG_PATH = "./configs/val/unimernet_tiny_local.yaml"
IMAGE_PATH = "../outputs/math_regions/keyframe_003_68.00s_region_01.jpg"

OUTPUT_DIR = "../outputs/unimernet_tests"


def create_variants(image):
    """Create preprocessing variants of the complete equation."""
    image = image.convert("RGB")
    gray = ImageOps.grayscale(image)

    # 1. Original image
    original = image.copy()

    # 2. Grayscale converted back to RGB
    grayscale = gray.convert("RGB")

    # 3. Inverted image
    inverted = ImageOps.invert(image.convert("RGB"))

    # 4. Enhanced contrast
    contrast = ImageEnhance.Contrast(grayscale).enhance(2.0)
    contrast = contrast.convert("RGB")

    # 5. Adaptive thresholding
    gray_array = np.array(gray)
    threshold_array = cv2.adaptiveThreshold(
        gray_array,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        11,
    )
    adaptive = Image.fromarray(threshold_array).convert("RGB")

    # 6. Additional upscaling: 4x instead of the usual 3x
    upscaled_4x = image.resize(
        (image.width * 4, image.height * 4),
        Image.Resampling.LANCZOS,
    )

    return [
        ("original", original, 3),
        ("grayscale", grayscale, 3),
        ("inverted", inverted, 3),
        ("contrast", contrast, 3),
        ("adaptive_threshold", adaptive, 3),
        ("upscaled_4x", upscaled_4x, 1),
    ]


def main():
    if not os.path.isfile(CONFIG_PATH):
        print(f"Config not found: {os.path.abspath(CONFIG_PATH)}")
        return

    if not os.path.isfile(IMAGE_PATH):
        print(f"Image not found: {os.path.abspath(IMAGE_PATH)}")
        return

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")

    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")

    print("\nLoading UniMERNet Tiny...")
    args = type("Args", (), {
        "cfg_path": CONFIG_PATH,
        "options": None
    })()

    config = Config(args)
    task = tasks.setup_task(config)
    model = task.build_model(config)
    model = model.to(device)
    model.eval()

    processor_config = config.config.preprocess.vis_processor.eval
    vis_processor = load_processor(
        processor_config.name,
        processor_config,
    )

    with Image.open(IMAGE_PATH) as file:
        source_image = file.convert("RGB")

    print(f"Source image size: {source_image.size}")
    variants = create_variants(source_image)
    results = []

    for name, candidate, scale in variants:
        print(f"\n{'=' * 55}")
        print(f"TEST: {name}")
        print("=" * 55)

        # Save the actual candidate before model preprocessing.
        saved_path = os.path.join(OUTPUT_DIR, f"{name}.png")
        candidate.save(saved_path)

        # All variants use the same final 3x scale, except the
        # explicit 4x test, which is already enlarged.
        if name != "upscaled_4x":
            candidate = candidate.resize(
                (candidate.width * scale, candidate.height * scale),
                Image.Resampling.LANCZOS,
            )

        image_array = np.array(candidate.convert("RGB"))
        processed_image = vis_processor(image_array)

        print("Processed tensor shape:", processed_image.shape)
        print(
            "Pixel range:",
            round(processed_image.min().item(), 3),
            "to",
            round(processed_image.max().item(), 3),
        )

        image_tensor = processed_image.unsqueeze(0).to(device)

        with torch.inference_mode():
            output = model.generate({"image": image_tensor})

        prediction = output["pred_str"][0]
        print("Predicted LaTeX:")
        print(prediction)

        results.append((name, prediction))

    print("\n\n========== FINAL COMPARISON ==========")
    for name, prediction in results:
        print(f"\n[{name}]")
        print(prediction)

    print(f"\nSaved test images in: {os.path.abspath(OUTPUT_DIR)}")
    print("Compare predictions manually; no automatic accuracy score is available.")


if __name__ == "__main__":
    main()
