import cv2
import os
import numpy as np
import matplotlib.pyplot as plt


# -----------------------------------
# Configuration
# -----------------------------------

frames_folder = "outputs/sampled_frames"

# Pixels brighter than this are considered
# part of the writing/content.
BRIGHTNESS_THRESHOLD = 40


# -----------------------------------
# Get sampled frames
# -----------------------------------

frame_files = sorted([
    file for file in os.listdir(frames_folder)
    if file.endswith(".jpg")
])


print(f"Total sampled frames: {len(frame_files)}")


# -----------------------------------
# Storage
# -----------------------------------

timestamps = []
differences = []
ink_ratios = []


previous_gray = None


# -----------------------------------
# Process frames
# -----------------------------------

for file in frame_files:

    frame_path = os.path.join(
        frames_folder,
        file
    )

    frame = cv2.imread(frame_path)

    if frame is None:
        continue


    # --------------------------------
    # Convert to grayscale
    # --------------------------------

    gray = cv2.cvtColor(
        frame,
        cv2.COLOR_BGR2GRAY
    )


    # Resize for faster processing
    gray = cv2.resize(
        gray,
        (320, 180)
    )


    # --------------------------------
    # Calculate ink/content ratio
    # --------------------------------

    # Create a mask of bright pixels.
    # White, red and blue writing will
    # generally be brighter than the
    # black background.

    ink_mask = gray > BRIGHTNESS_THRESHOLD

    ink_ratio = np.mean(ink_mask) * 100


    # --------------------------------
    # Calculate visual difference
    # --------------------------------

    if previous_gray is None:

        difference_score = 0

    else:

        difference = cv2.absdiff(
            gray,
            previous_gray
        )

        difference_score = np.mean(
            difference
        )


    # --------------------------------
    # Extract timestamp
    # --------------------------------

    timestamp = float(
        file.split("_")[-1].replace("s.jpg", "")
    )


    # --------------------------------
    # Store results
    # --------------------------------

    timestamps.append(timestamp)
    differences.append(difference_score)
    ink_ratios.append(ink_ratio)


    # Current frame becomes previous
    previous_gray = gray


# -----------------------------------
# Print sample results
# -----------------------------------

print("\nContent Analysis")
print("----------------")

for i in range(min(20, len(timestamps))):

    print(
        f"Time: {timestamps[i]:6.2f}s"
        f" | Difference: {differences[i]:6.3f}"
        f" | Ink: {ink_ratios[i]:6.2f}%"
    )


# -----------------------------------
# Find ranges
# -----------------------------------

print("\nSignal Ranges")
print("-------------")

print(
    f"Difference min: {min(differences):.3f}"
)

print(
    f"Difference max: {max(differences):.3f}"
)

print(
    f"Ink ratio min: {min(ink_ratios):.2f}%"
)

print(
    f"Ink ratio max: {max(ink_ratios):.2f}%"
)


# -----------------------------------
# Plot visual difference
# -----------------------------------

plt.figure(figsize=(12, 5))

plt.plot(
    timestamps,
    differences
)

plt.xlabel("Time (seconds)")
plt.ylabel("Visual Difference")
plt.title("Visual Difference Over Time")

plt.grid(True)
plt.tight_layout()

plt.savefig(
    "outputs/visual_difference.png",
    dpi=150
)

plt.show()


# -----------------------------------
# Plot ink/content ratio
# -----------------------------------

plt.figure(figsize=(12, 5))

plt.plot(
    timestamps,
    ink_ratios
)

plt.xlabel("Time (seconds)")
plt.ylabel("Ink / Content (%)")
plt.title("Written Content Over Time")

plt.grid(True)
plt.tight_layout()

plt.savefig(
    "outputs/ink_content_ratio.png",
    dpi=150
)

plt.show()

