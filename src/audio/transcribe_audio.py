
import json
import os
from pathlib import Path
from faster_whisper import WhisperModel
import soundfile as sf

PROJECT_ROOT = Path(__file__).resolve().parents[2]

WORKSPACE = Path(os.environ.get("LECTURE_WORKSPACE", PROJECT_ROOT))
INPUT_DIR = WORKSPACE / "outputs" / "audio"
OUTPUT_DIR = WORKSPACE / "outputs" / "transcripts"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Start with the small model for initial testing.
MODEL_SIZE = "small"


def main():
    # CPU mode is the most reliable initial setup on Windows.
    # We can enable GPU acceleration later.
    model = WhisperModel(
        MODEL_SIZE,
        device="cpu",
        compute_type="int8"
    )

    audio_files = sorted(INPUT_DIR.glob("*.wav"))

    if not audio_files:
        print("No WAV files found.")
        return

    for audio_path in audio_files:
        print(f"\nTranscribing: {audio_path.name}")

        audio, sample_rate = sf.read(
            str(audio_path),
            dtype="float32"
        )

        assert sample_rate == 16000, "Expected 16 kHz audio"

        segments, info = model.transcribe(
            audio,
            language="en",
            beam_size=5,
            vad_filter=True
        )

        transcript = []

        for segment in segments:
            transcript.append({
                "start": round(segment.start, 2),
                "end": round(segment.end, 2),
                "text": segment.text.strip()
            })

        output_json = OUTPUT_DIR / f"{audio_path.stem}.json"
        output_txt = OUTPUT_DIR / f"{audio_path.stem}.txt"

        with output_json.open("w", encoding="utf-8") as file:
            json.dump(
                transcript,
                file,
                indent=2,
                ensure_ascii=False
            )

        with output_txt.open("w", encoding="utf-8") as file:
            for item in transcript:
                file.write(
                    f"[{item['start']:.2f} - {item['end']:.2f}] "
                    f"{item['text']}\n"
                )

        print(f"Language: {info.language}")
        print(f"Segments: {len(transcript)}")
        print(f"Saved: {output_json.name}")
        print(f"Saved: {output_txt.name}")

    print("\nTranscription complete!")


if __name__ == "__main__":
    main()
