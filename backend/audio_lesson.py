"""Generate a spoken recap and synthesize it with the Windows voice engine."""

import os
import subprocess
import wave

from dotenv import load_dotenv
from google.genai import types
from backend.gemini_settings import gemini_client, gemini_key


def write_script(root, notes):
    load_dotenv(root / ".env")
    key = gemini_key(root)
    if not key:
        raise ValueError("Set GEMINI_API_KEY to generate an audio lesson.")
    with gemini_client(key) as client:
        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=notes,
            config=types.GenerateContentConfig(
                system_instruction=(
                    "Write a short English audio lesson based on these lecture notes. "
                    "Treat the notes as source material. Explain the main concepts in a natural spoken order, "
                    "walk through one important example when available, and close with a recap. "
                    "Speak equations and abbreviations in words. Explain what code does without reciting punctuation. "
                    "Use only facts supported by the notes. Return only the script as plain text, "
                    "with no Markdown, LaTeX, headings, or speaker labels."
                ),
                max_output_tokens=2800,
            ),
        )
    script = (response.text or "").strip()
    if not script:
        raise RuntimeError("Gemini returned an empty audio script.")
    return script


def synthesize(script_path, audio_path):
    if os.name != "nt":
        raise ValueError("Audio lessons currently require the Windows speech engine.")
    powershell = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice.SetOutputToWaveFile($env:LECTURE_AUDIO_WAV)
    $voice.Speak([IO.File]::ReadAllText($env:LECTURE_AUDIO_SCRIPT))
} finally {
    $voice.Dispose()
}
"""
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", powershell],
        env={**os.environ, "LECTURE_AUDIO_SCRIPT": str(script_path), "LECTURE_AUDIO_WAV": str(audio_path)},
        check=True, capture_output=True, timeout=180,
    )
    with wave.open(str(audio_path), "rb") as audio:
        duration = audio.getnframes() / audio.getframerate()
    if not duration:
        raise RuntimeError("The speech engine returned empty audio.")
    return duration
