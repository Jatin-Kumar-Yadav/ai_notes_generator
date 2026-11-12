import json
import re
import shutil
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit
from imageio_ffmpeg import get_ffmpeg_exe


def video_id(url):
    try:
        parts = urlsplit(url.strip())
        host = parts.hostname
        if parts.scheme != "https" or parts.username or parts.password or parts.port not in (None, 443):
            return None
    except ValueError:
        return None
    if host == "youtu.be":
        identifier = parts.path.removeprefix("/")
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        if parts.path == "/watch":
            identifier, *_ = parse_qs(parts.query).get("v", [""])
        else:
            match = re.fullmatch(r"/(?:shorts|embed)/([^/]+)", parts.path)
            identifier = match[1] if match else ""
    else:
        return None
    return identifier if re.fullmatch(r"[A-Za-z0-9_-]{11}", identifier) else None


def download_video(url, destination, max_bytes):
    destination.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()
    command = [
        sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-plugin-dirs",
        "--no-playlist", "--no-cache-dir", "--no-progress", "--max-filesize", str(max_bytes),
        "--socket-timeout", "20", "--retries", "2", "--js-runtimes", "node",
        "--ffmpeg-location", shutil.which(ffmpeg) or ffmpeg,
        "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]",
        "--merge-output-format", "mp4", "--print", "after_move:%(title)j",
        "-o", str(destination), "--", url,
    ]
    result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", timeout=900)
    if not destination.is_file() or result.returncode or destination.stat().st_size > max_bytes:
        raise RuntimeError("YouTube media is unavailable or exceeds the size limit.")
    return json.loads(result.stdout.splitlines()[-1])
