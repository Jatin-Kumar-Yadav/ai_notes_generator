import cv2
import os
import pytesseract


# ==========================================
# Configuration
# ==========================================

frames_folder = "outputs/detected_keyframes"
output_file = "outputs/ocr_results.txt"


# ==========================================
# Tesseract configuration
# ==========================================

# If "tesseract" works directly in your
# terminal, you can leave this commented.

# pytesseract.pytesseract.tesseract_cmd = (
#     r"C:\Program Files\Tesseract-OCR\tesseract.exe"
# )


# ==========================================
# Get key frames
# ==========================================

frame_files = sorted([
    file for file in os.listdir(frames_folder)
    if file.endswith(".jpg")
])


print(
    f"Key frames found: "
    f"{len(frame_files)}"
)


# ==========================================
# Open output file
# ==========================================

with open(
    output_file,
    "w",
    encoding="utf-8"
) as output:

    # ======================================
    # Process every key frame
    # ======================================

    for file in frame_files:

        frame_path = os.path.join(
            frames_folder,
            file
        )

        frame = cv2.imread(
            frame_path
        )

        if frame is None:

            print(
                f"Could not read: {file}"
            )

            continue


        # ----------------------------------
        # Convert to grayscale
        # ----------------------------------

        gray = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2GRAY
        )


        # ----------------------------------
        # Resize image
        # ----------------------------------

        # Enlarging helps OCR recognize
        # small handwritten characters.

        gray = cv2.resize(
            gray,
            None,
            fx=2,
            fy=2,
            interpolation=cv2.INTER_CUBIC
        )


        # ----------------------------------
        # Threshold
        # ----------------------------------

        _, threshold = cv2.threshold(
            gray,
            0,
            255,
            cv2.THRESH_BINARY
            + cv2.THRESH_OTSU
        )


        # ----------------------------------
        # OCR
        # ----------------------------------

        text = pytesseract.image_to_string(
            threshold,
            config="--psm 6"
        )


        # ----------------------------------
        # Save result
        # ----------------------------------

        output.write(
            f"\n{'=' * 60}\n"
        )

        output.write(
            f"FRAME: {file}\n"
        )

        output.write(
            f"{'=' * 60}\n"
        )

        output.write(
            text.strip()
        )

        output.write("\n")


        print(
            f"Processed: {file}"
        )


print("\nOCR Complete")
print("------------")
print(
    f"Results saved to: "
    f"{output_file}"
)
