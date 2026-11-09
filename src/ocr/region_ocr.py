import cv2
import os
import pytesseract


# ==========================================
# Configuration
# ==========================================

input_folder = "outputs/detected_keyframes"
output_folder = "outputs/ocr_regions"

os.makedirs(output_folder, exist_ok=True)


# ==========================================
# Tesseract path
# ==========================================

# Uncomment this if Tesseract is not
# available directly from the terminal.

# pytesseract.pytesseract.tesseract_cmd = (
#     r"C:\Program Files\Tesseract-OCR\tesseract.exe"
# )


# ==========================================
# Get key frames
# ==========================================

frame_files = sorted([
    f for f in os.listdir(input_folder)
    if f.endswith(".jpg")
])


print(
    f"Key frames found: {len(frame_files)}"
)


# ==========================================
# Process frames
# ==========================================

for file in frame_files:

    image_path = os.path.join(
        input_folder,
        file
    )

    image = cv2.imread(image_path)

    if image is None:
        continue


    height, width = image.shape[:2]


    # ======================================
    # Region 1 — Question / printed text
    # ======================================

    # Top ~18% of frame
    question_region = image[
        0:int(height * 0.18),
        :
    ]


    # ======================================
    # Region 2 — Handwritten content
    # ======================================

    # Everything below question
    math_region = image[
        int(height * 0.18):,
        :
    ]


    # ======================================
    # Preprocess question region
    # ======================================

    question_gray = cv2.cvtColor(
        question_region,
        cv2.COLOR_BGR2GRAY
    )

    question_gray = cv2.resize(
        question_gray,
        None,
        fx=2,
        fy=2,
        interpolation=cv2.INTER_CUBIC
    )


    _, question_binary = cv2.threshold(
        question_gray,
        0,
        255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )


    # ======================================
    # Preprocess math region
    # ======================================

    math_gray = cv2.cvtColor(
        math_region,
        cv2.COLOR_BGR2GRAY
    )

    math_gray = cv2.resize(
        math_gray,
        None,
        fx=2,
        fy=2,
        interpolation=cv2.INTER_CUBIC
    )


    _, math_binary = cv2.threshold(
        math_gray,
        0,
        255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )


    # ======================================
    # OCR question
    # ======================================

    question_text = pytesseract.image_to_string(
        question_binary,
        config="--psm 6"
    )


    # ======================================
    # OCR handwritten region
    # ======================================

    math_text = pytesseract.image_to_string(
        math_binary,
        config="--psm 11"
    )


    # ======================================
    # Save preprocessed regions
    # ======================================

    cv2.imwrite(
        os.path.join(
            output_folder,
            f"{file}_question.jpg"
        ),
        question_binary
    )

    cv2.imwrite(
        os.path.join(
            output_folder,
            f"{file}_math.jpg"
        ),
        math_binary
    )


    # ======================================
    # Print results
    # ======================================

    print("\n" + "=" * 60)

    print(
        f"FRAME: {file}"
    )

    print("=" * 60)


    print("\nQUESTION REGION:")
    print("----------------")

    print(
        question_text.strip()
    )


    print("\nMATH REGION:")
    print("------------")

    print(
        math_text.strip()
    )


print("\nRegion OCR complete.")
print(
    f"Preprocessed regions saved to: "
    f"{output_folder}"
)
