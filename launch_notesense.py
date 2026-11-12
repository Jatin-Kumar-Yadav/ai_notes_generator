"""Set up NoteSense and open its local website."""

import getpass
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import venv
import webbrowser
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
ENVIRONMENT = ROOT / ".venv"
PYTHON = ENVIRONMENT / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
STATE = ROOT / "outputs" / ".launcher"
REQUIREMENTS = ROOT / "requirements.txt"
LOCK = FRONTEND / "package-lock.json"
INSTANCE = hashlib.sha256(os.path.normcase(str(ROOT)).encode()).hexdigest()


def run(command, cwd=ROOT):
    subprocess.run(command, cwd=cwd, check=True)


def fingerprint(paths):
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def stamp_matches(path, value):
    try:
        return path.read_text(encoding="utf-8") == value
    except (FileNotFoundError, UnicodeError):
        return False


def write_stamp(path, value):
    path.write_text(value, encoding="utf-8")


def setup_python():
    if not PYTHON.is_file() or subprocess.run(
        [str(PYTHON), "-c", "import sys; raise SystemExit(sys.version_info[:2] != (3, 13))"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode:
        print("Creating the local Python environment…", flush=True)
        venv.EnvBuilder(with_pip=True).create(ENVIRONMENT)
    version = fingerprint([REQUIREMENTS]) + str(PYTHON)
    stamp = ENVIRONMENT / ".notesense-requirements"
    installed = installed_python_packages()
    if installed and stamp_matches(stamp, version):
        return
    if not installed or not python_requirements_satisfied():
        print("Installing Python packages…", flush=True)
        run([str(PYTHON), "-m", "pip", "install", "--disable-pip-version-check", "--no-compile", "-r", str(REQUIREMENTS)])
        if not installed_python_packages():
            raise RuntimeError("Python packages were installed, but NoteSense could not import them.")
    write_stamp(stamp, version)


def python_requirements_satisfied():
    return subprocess.run(
        [str(PYTHON), "-m", "pip", "install", "--dry-run", "--no-index",
         "--disable-pip-version-check", "-r", str(REQUIREMENTS)],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0


def installed_python_packages():
    return subprocess.run(
        [str(PYTHON), "-c", "import fastapi, uvicorn, cv2, faster_whisper, imageio_ffmpeg, yt_dlp; from google import genai"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0


def setup_frontend():
    inputs = [
        FRONTEND / "index.html", FRONTEND / "vite.config.js", FRONTEND / "package.json", LOCK,
        *[path for folder in ("src", "public") for path in (FRONTEND / folder).rglob("*") if path.is_file()],
    ]
    version = fingerprint(inputs)
    dist = FRONTEND / "dist"
    build_stamp = dist / ".notesense-build"
    if (dist / "index.html").is_file():
        if stamp_matches(build_stamp, version):
            return
        if stamp_matches(STATE / "frontend", version):
            write_stamp(build_stamp, version)
            return
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise RuntimeError("Install Node.js from https://nodejs.org/ and run the launcher again.")
    modules = FRONTEND / "node_modules"
    if not npm_lock_matches(modules):
        print("Installing browser app packages…", flush=True)
        run([npm, "ci", "--prefer-offline", "--no-audit", "--no-fund"], cwd=FRONTEND)
    print("Building the browser app…", flush=True)
    run([npm, "run", "build", "--", "--configLoader", "runner"], cwd=FRONTEND)
    write_stamp(build_stamp, version)


def npm_lock_matches(modules):
    try:
        expected = json.loads(LOCK.read_text(encoding="utf-8"))["packages"]
        installed = json.loads((modules / ".package-lock.json").read_text(encoding="utf-8"))["packages"]
        manifest = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError, KeyError):
        return False
    for key in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
        if manifest.get(key, {}) != expected.get("", {}).get(key, {}):
            return False
    return all(
        name in expected and all(package.get(key) == expected[name].get(key) for key in ("version", "integrity"))
        and (FRONTEND / name / "package.json").is_file()
        for name, package in installed.items()
    ) and all(
        name in installed or package.get("optional")
        for name, package in expected.items() if name
    )


def configure_key():
    env_file = ROOT / ".env"
    if os.getenv("GEMINI_API_KEY") or env_file.is_file() or not (sys.stdin.isatty() and sys.stdout.isatty()):
        return
    print("A Gemini API key enables note generation, study chat, quizzes, and audio scripts.")
    key = getpass.getpass("Gemini API key (Enter to skip): ").strip()
    if key:
        with env_file.open("x", encoding="utf-8") as config:
            config.write(f"GEMINI_API_KEY={json.dumps(key)}\n")


def is_notesense(port):
    try:
        with urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.6) as response:
            return json.load(response) == {"app": "NoteSense", "instance": INSTANCE}
    except (OSError, URLError, ValueError):
        return False


def open_website(port):
    url = f"http://127.0.0.1:{port}/"
    print(f"NoteSense is open at {url}", flush=True)
    webbrowser.open(url)


def available_port():
    free = None
    for port in range(8000, 8010):
        if is_notesense(port):
            return port, True
        if free is not None:
            continue
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
        free = port
    if free is not None:
        return free, False
    raise RuntimeError("Ports 8000 through 8009 are busy. Close an unused local server and try again.")


def serve():
    port, running = available_port()
    if running:
        open_website(port)
        return 0
    print("Starting NoteSense. Keep this window open while you use the app.", flush=True)
    with subprocess.Popen(
        [str(PYTHON), "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT,
    ) as server:
        try:
            for _ in range(120):
                if server.poll() is not None:
                    raise RuntimeError("The local server could not start. Check the message above.")
                if is_notesense(port):
                    open_website(port)
                    return server.wait()
                time.sleep(0.25)
            raise RuntimeError("The local server did not become ready in time.")
        finally:
            if server.poll() is None:
                server.terminate()


def main():
    if sys.version_info[:2] != (3, 13):
        raise RuntimeError("NoteSense setup requires Python 3.13.")
    port, running = available_port()
    if running:
        open_website(port)
        return 0
    setup_python()
    setup_frontend()
    configure_key()
    return serve()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"\nNoteSense could not start: {error}", file=sys.stderr)
        sys.exit(1)
