import cv2
import os


# ==========================================
# Configuration
# ==========================================

input_folder = "outputs/detected_keyframes"
output_folder = "outputs/ocr_preprocessed"

os.makedirs(output_folder, exist_ok=True)


# ==========================================
# Select one representative frame
# ==========================================

files = sorted([
    f for f in os.listdir(input_folder)
    if f.endswith(".jpg")
])

if not files:
    print("No key frames found.")
    exit()


# Use the first frame initially
filename = files[0]

image_path = os.path.join(
    input_folder,
    filename
)

image = cv2.imread(image_path)

if image is None:
    print("Could not read image.")
    exit()


print(f"Testing frame: {filename}")


# ==========================================
# Convert to grayscale
# ==========================================

gray = cv2.cvtColor(
    image,
    cv2.COLOR_BGR2GRAY
)


# ==========================================
# Resize
# ==========================================

gray = cv2.resize(
    gray,
    None,
    fx=2,
    fy=2,
    interpolation=cv2.INTER_CUBIC
)


# ==========================================
# Method 1: OTSU threshold
# ==========================================

_, otsu = cv2.threshold(
    gray,
    0,
    255,
    cv2.THRESH_BINARY + cv2.THRESH_OTSU
)


# ==========================================
# Method 2: Adaptive threshold
# ==========================================

adaptive = cv2.adaptiveThreshold(
    gray,
    255,
    cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
    cv2.THRESH_BINARY,
    31,
    10
)


# ==========================================
# Method 3: Simple threshold
# ==========================================

_, simple = cv2.threshold(
    gray,
    80,
    255,
    cv2.THRESH_BINARY
)


# ==========================================
# Save all versions
# ==========================================

cv2.imwrite(
    os.path.join(
        output_folder,
        "01_original_gray.jpg"
    ),
    gray
)

cv2.imwrite(
    os.path.join(
        output_folder,
        "02_otsu.jpg"
    ),
    otsu
)

cv2.imwrite(
    os.path.join(
        output_folder,
        "03_adaptive.jpg"
    ),
    adaptive
)

cv2.imwrite(
    os.path.join(
        output_folder,
        "04_simple.jpg"
    ),
    simple
)


print("\nPreprocessing complete.")
print(
    f"Images saved to: {output_folder}"
)
