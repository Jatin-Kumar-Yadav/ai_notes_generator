"""Read and update the Gemini credential in the local project settings."""

import os
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from threading import Lock

from dotenv import dotenv_values, set_key
from google import genai
from google.genai import types


_write_lock = Lock()


def gemini_key(root):
    values = dotenv_values(root / ".env", interpolate=False)
    return values.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")


def gemini_client(key, *, timeout=60_000, attempts=3):
    return genai.Client(api_key=key, http_options=types.HttpOptions(
        timeout=timeout,
        retry_options=types.HttpRetryOptions(
            attempts=attempts, initial_delay=1, max_delay=4, http_status_codes=[502, 503, 504],
        ),
    ))

def save_gemini_key(root, key):
    settings = root / ".env"
    with _write_lock, TemporaryDirectory(dir=root, prefix=".gemini-settings-") as folder:
        staged = Path(folder) / ".env"
        if settings.is_file():
            copyfile(settings, staged)
        set_key(staged, "GEMINI_API_KEY", key, quote_mode="always", encoding="utf-8")
        staged.replace(settings)
