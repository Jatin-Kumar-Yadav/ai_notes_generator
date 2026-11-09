import cv2
import os
import numpy as np
import matplotlib.pyplot as plt


# -----------------------------------
# Configuration
# -----------------------------------

frames_folder = "outputs/keyframes"
candidate_folder = "outputs/change_candidates"


# -----------------------------------
# Create candidate folder
# -----------------------------------

os.makedirs(candidate_folder, exist_ok=True)


# -----------------------------------
# Get all extracted frames
# -----------------------------------

frame_files = sorted([
    file for file in os.listdir(frames_folder)
    if file.endswith(".jpg")
])

print(f"Total frames found: {len(frame_files)}")


# -----------------------------------
# Compare consecutive frames
# -----------------------------------

timestamps = []
differences = []

previous_frame = None


for file in frame_files:

    # Read frame
    frame_path = os.path.join(frames_folder, file)
    frame = cv2.imread(frame_path)

    if frame is None:
        continue

    # Convert to grayscale
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    # Resize for faster comparison
    gray = cv2.resize(gray, (320, 180))

    # First frame
    if previous_frame is None:

        previous_frame = gray

        timestamps.append(0)
        differences.append(0)

        continue

    # Calculate absolute pixel difference
    difference = cv2.absdiff(gray, previous_frame)

    # Average difference between the two frames
    difference_score = np.mean(difference)

    # Extract timestamp from filename
    timestamp = float(
        file.split("_")[-1].replace("s.jpg", "")
    )

    timestamps.append(timestamp)
    differences.append(difference_score)

    # Current frame becomes previous frame
    previous_frame = gray


# -----------------------------------
# Print first 20 results
# -----------------------------------

print("\nFrame Difference Analysis")
print("------------------------")

for i in range(min(20, len(timestamps))):

    print(
        f"Time: {timestamps[i]:6.2f}s"
        f"   Difference: {differences[i]:.2f}"
    )


# -----------------------------------
# Find strongest visual changes
# -----------------------------------

number_of_candidates = 15

top_indices = np.argsort(differences)[-number_of_candidates:]

# Put them in chronological order
top_indices = sorted(top_indices)


print("\nStrongest Visual Changes")
print("------------------------")


# -----------------------------------
# Save candidate frames
# -----------------------------------

for count, index in enumerate(top_indices, start=1):

    filename = frame_files[index]

    source_path = os.path.join(
        frames_folder,
        filename
    )

    frame = cv2.imread(source_path)

    if frame is None:
        continue

    timestamp = timestamps[index]

    output_filename = (
        f"change_{count:02d}_{timestamp:.2f}s.jpg"
    )

    output_path = os.path.join(
        candidate_folder,
        output_filename
    )

    cv2.imwrite(
        output_path,
        frame
    )

    print(
        f"{count:02d}. "
        f"{timestamp:.2f}s"
        f" → difference = {differences[index]:.2f}"
    )


# -----------------------------------
# Plot visual differences
# -----------------------------------

plt.figure(figsize=(12, 5))

plt.plot(
    timestamps,
    differences
)

plt.xlabel("Time (seconds)")
plt.ylabel("Visual Difference Score")
plt.title("Visual Changes in Vid-Lec-1")

plt.grid(True)

plt.tight_layout()

plt.show()
