#!/usr/bin/env python3
"""Install and verify the backend's Windows runtime dependencies.

This script is intentionally safe to run on every start. pip leaves already
satisfied packages untouched. Installation output is mirrored to
windows_install.log so failures can be diagnosed without exposing secrets.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT / "windows_install.log"


def run_streaming(command: list[str], log_file) -> int:
    print("+ " + subprocess.list2cmdline(command), flush=True)
    try:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
    except OSError as exc:
        print(f"ERROR: could not start command ({type(exc).__name__}: {exc})", flush=True)
        return 1

    assert process.stdout is not None
    for line in process.stdout:
        print(line, end="", flush=True)
        log_file.write(line)
        log_file.flush()
    return process.wait()


def main() -> int:
    if sys.version_info < (3, 12):
        print(
            f"ERROR: Python 3.12 or newer is required; found {sys.version.split()[0]}.",
            flush=True,
        )
        return 2

    print(f"Python: {sys.version.split()[0]} ({sys.executable})", flush=True)
    print("Checking/installing backend dependencies. Already installed packages are kept.", flush=True)
    command = [
        sys.executable, "-m", "pip", "install",
        "--disable-pip-version-check",
        "--no-input",
        "--progress-bar", "off",
        "--prefer-binary",
        "--only-binary=:all:",
        "--timeout", "20",
        "--retries", "1",
        "-r", str(ROOT / "requirements.txt"),
    ]

    try:
        with LOG_PATH.open("w", encoding="utf-8") as log_file:
            log_file.write(f"Python: {sys.version}\n")
            code = run_streaming(command, log_file)
            if code:
                print(
                    f"ERROR: pip could not install requirements (exit code {code}). "
                    f"See {LOG_PATH}.",
                    flush=True,
                )
                return code

            print("\nChecking installed package consistency...", flush=True)
            code = run_streaming([sys.executable, "-m", "pip", "check"], log_file)
            if code:
                print(f"ERROR: pip check failed. See {LOG_PATH}.", flush=True)
                return code

            print("\nChecking required imports...", flush=True)
            smoke = (
                "import flask, waitress, cryptography, dotenv; "
                "print('OK: Flask', flask.__version__ if hasattr(flask, '__version__') else 'installed'); "
                "print('OK: Waitress', waitress.__version__ if hasattr(waitress, '__version__') else 'installed'); "
                "print('OK: Cryptography', cryptography.__version__); "
                "print('OK: python-dotenv imported')"
            )
            code = run_streaming([sys.executable, "-c", smoke], log_file)
            if code:
                print(f"ERROR: a required module cannot be imported. See {LOG_PATH}.", flush=True)
                return code
    except OSError as exc:
        print(f"ERROR: cannot write installation log ({type(exc).__name__}).", flush=True)
        return 2

    print("\nOK: Windows Python dependencies are ready.", flush=True)
    print(f"Install log: {LOG_PATH}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
