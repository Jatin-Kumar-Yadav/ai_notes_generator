
import json
import os
import time
import re
from pathlib import Path

from dotenv import dotenv_values, load_dotenv
from google import genai
from google.genai import types




# ============================================================
# CONFIGURATION
# Run from the AI_Notes_Generator project root
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")

WORKSPACE = Path(os.environ.get("LECTURE_WORKSPACE", PROJECT_ROOT))
TRANSCRIPT_DIR = WORKSPACE / "outputs/transcripts"
FUSION_DIR = WORKSPACE / "outputs/fusion"
OUTPUT_DIR = WORKSPACE / "outputs/generated_notes"

MODEL_NAME = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.5-flash"
)

# Start with one video. Set to None for all videos.
VIDEO_FILTER = None if "LECTURE_WORKSPACE" in os.environ else "Vid-Lec-1"

MAX_IMAGES = 20
MAX_OCR_PER_FRAME = 30
MAX_RETRIES = 3

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# LOAD JSON
# ============================================================

def load_json(path):

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


# ============================================================
# LOAD COMPLETE TRANSCRIPT
# ============================================================

def load_transcript(video_name):

    path = TRANSCRIPT_DIR / f"{video_name}.json"
    if not path.exists():
        supplied = TRANSCRIPT_DIR / f"{video_name}.txt"
        if supplied.is_file():
            return supplied.read_text(encoding="utf-8")

    if not path.exists():
        raise FileNotFoundError(path)

    data = load_json(path)

    if isinstance(data, dict):
        segments = data.get("segments", [])
    elif isinstance(data, list):
        segments = data
    else:
        raise ValueError("Invalid transcript format")

    lines = []

    for segment in segments:

        start = float(segment["start"])
        end = float(segment["end"])
        text = segment["text"].strip()

        if text:
            lines.append(
                f"[{start:.2f}s - {end:.2f}s] {text}"
            )

    return "\n".join(lines)


# ============================================================
# LOAD FUSION DATA
# ============================================================

def load_fusion(video_name):

    path = FUSION_DIR / f"{video_name}.json"

    if not path.exists():
        raise FileNotFoundError(path)

    records = load_json(path)

    return sorted(
        records,
        key=lambda record: float(record["timestamp"])
    )


# ============================================================
# PREPARE OCR EVIDENCE
# ============================================================

def prepare_ocr(record):

    predictions = record.get(
        "ocr_predictions",
        []
    )

    formatted = []

    for prediction in predictions[:MAX_OCR_PER_FRAME]:

        latex = prediction.get("latex", "").strip()

        if not latex:
            continue

        formatted.append({
            "image": prediction.get("image"),
            "variant": prediction.get("variant"),
            "latex": latex
        })

    return formatted


# ============================================================
# BUILD MULTIMODAL CONTENT
# ============================================================

def build_contents(video_name, transcript, records):

    prompt = f"""
You are an expert mathematics lecturer and academic note writer.

Your task is to reconstruct accurate, well-organized lecture
notes using three sources of evidence:

1. The complete timestamped lecture transcript.
2. Original video keyframe images showing handwritten mathematics.
3. UniMERNet mathematical OCR predictions.

IMPORTANT SOURCE RULES:

- Treat original keyframe images as primary evidence for equations.
- Use the transcript to understand spoken explanations.
- Treat OCR predictions as potentially inaccurate hints.
- Never assume OCR output is correct.
- Cross-check mathematical symbols, values, units, and steps.
- Do not invent equations or steps that are not supported.
- Clearly flag expressions that cannot be verified.
- Preserve the order in which concepts were taught.
- Do not repeat explanations from overlapping keyframes.
- Do not omit content simply because no keyframe was detected.
- Distinguish the lecturer's worked solution from any
  additional mathematical clarification you provide.

OUTPUT FORMAT:

Write detailed, student-friendly Markdown notes.
Write inline math as $...$. For display math, place the opening and closing
$$ on their own lines, with the equation between them.

Include:

# Lecture Title

## 1. Topic Overview
Explain the main topic of the lecture.

## 2. Key Concepts
Explain important mathematical ideas and definitions.

## 3. Important Formulas
Use correctly formatted LaTeX equations.

## 4. Worked Examples
For each example:
- State the problem.
- Identify given information.
- Explain the required result.
- Show the solution step by step.
- Include units and the final answer.
- Add source ranges to worked-example headings in seconds, like
  [16.00s - 53.00s]. Use the supplied timestamps.

## 5. Important Explanations
Include useful reasoning provided by the lecturer.

## 6. Key Takeaways
Summarize the most important points.

## 7. Uncertain or Missing Information
List any unclear equations or incomplete explanations.

Additional instructions:
- Keep the notes accurate and organized.
- Use Markdown headings and mathematical LaTeX.
- Avoid unnecessary repetition.
- Do not copy nonsensical OCR output into the notes.
- Do not fabricate missing numerical values.
- If a mathematical result is independently calculated,
  label it as a derived clarification when appropriate.

VIDEO: {video_name}

COMPLETE LECTURE TRANSCRIPT:

{transcript}
"""

    if not records:
        prompt += (
            "\nOnly transcript evidence was supplied. Do not imply the video was seen. "
            "Only include timestamps explicitly present in the transcript."
        )

    contents = [
        types.Part.from_text(text=prompt)
    ]

    selected_records = records
    if len(records) > MAX_IMAGES:
        selected_records = [
            records[index * (len(records) - 1) // (MAX_IMAGES - 1)]
            for index in range(MAX_IMAGES)
        ]

    for record in selected_records:

        timestamp = float(record["timestamp"])

        keyframe_path = (
            WORKSPACE / record["keyframe"]
        )

        ocr_data = prepare_ocr(record)

        evidence = {
            "timestamp": timestamp,
            "ocr_predictions": ocr_data
        }

        contents.append(
            types.Part.from_text(
                text=(
                    "\n\nKEYFRAME EVIDENCE:\n"
                    + json.dumps(
                        evidence,
                        ensure_ascii=False
                    )
                )
            )
        )

        if not keyframe_path.exists():

            print(
                f"Warning: Missing keyframe: "
                f"{keyframe_path}"
            )
            continue

        contents.append(
            types.Part.from_bytes(
                data=keyframe_path.read_bytes(),
                mime_type="image/jpeg"
            )
        )

    return contents

def clean_markdown(text):
    """Remove unnecessary Markdown escaping without modifying LaTeX."""

    # Remove escapes from Markdown formatting characters.
    # Preserve LaTeX commands such as \frac, \pi, and \text.
    text = re.sub(r'\\([#*>\-])', r'\1', text)

    # Remove HTML non-breaking spaces if generated.
    text = text.replace("&nbsp;", " ")
    text = text.replace("&#x20;", " ")

    # Normalize excessive blank lines.
    text = re.sub(r'\n{4,}', '\n\n\n', text)

    return text.strip() + "\n"


# ============================================================
# GENERATE NOTES
# ============================================================

def generate_notes(client, video_name):

    print(f"\nProcessing: {video_name}")

    transcript = load_transcript(video_name)
    records = load_fusion(video_name)

    print(f"Fusion records: {len(records)}")
    print(f"Keyframes selected: {min(len(records), MAX_IMAGES)}")

    contents = build_contents(
        video_name,
        transcript,
        records
    )

    output_path = OUTPUT_DIR / f"{video_name}.md"

    for attempt in range(1, MAX_RETRIES + 1):

        try:

            print(
                f"Sending request to Gemini "
                f"(attempt {attempt}/{MAX_RETRIES})..."
            )

            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=contents,
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    max_output_tokens=8192
                )
            )

            notes = response.text

            if not notes or not notes.strip():
                raise ValueError(
                    "Gemini returned an empty response."
                )

            notes = clean_markdown(notes)

            output_path.write_text(
                notes,
                encoding="utf-8"
            )

            print("Notes generated successfully!")
            print(f"Saved: {output_path}")
            print(f"Characters: {len(notes)}")

            return

        except Exception as error:

            print(f"Error: {error}")

            if attempt == MAX_RETRIES:
                print(
                    f"Failed to generate notes for "
                    f"{video_name}"
                )
                raise RuntimeError(f"Notes generation failed for {video_name}") from error

            wait_seconds = 2 ** attempt

            print(
                f"Retrying in {wait_seconds} seconds..."
            )

            time.sleep(wait_seconds)


# ============================================================
# MAIN
# ============================================================

def main():

    settings = dotenv_values(PROJECT_ROOT / ".env", interpolate=False)
    api_key = settings.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY not found in .env"
        )

    client = genai.Client(api_key=api_key)

    if VIDEO_FILTER:

        video_names = [VIDEO_FILTER]

    else:

        video_names = sorted(
            path.stem
            for path in FUSION_DIR.glob("*.json")
        )

    if not video_names:
        print("No fusion files found.")
        return

    print(f"Model: {MODEL_NAME}")
    print(f"Videos to process: {len(video_names)}")

    try:

        for video_name in video_names:
            generate_notes(client, video_name)

    finally:
        client.close()

    print("\nNote generation finished!")


if __name__ == "__main__":
    main()
