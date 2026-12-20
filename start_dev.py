#!/usr/bin/env python3
"""
Development startup script for DataQuery AI.
Prefers `uv run python main.py` for the backend and `npm run dev` for the frontend.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path


def start_backend() -> subprocess.Popen | None:
    backend_dir = Path("backend")
    if shutil.which("uv"):
        cmd = ["uv", "run", "python", "main.py"]
    else:
        venv_py = (
            backend_dir / "venv" / "Scripts" / "python.exe"
            if sys.platform == "win32"
            else backend_dir / "venv" / "bin" / "python"
        )
        if not venv_py.exists():
            print("Backend environment not found. Install uv or create backend/venv.")
            return None
        cmd = [str(venv_py), "main.py"]

    print(f"Starting backend: {' '.join(cmd)}")
    return subprocess.Popen(
        cmd,
        cwd=backend_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )


def start_frontend() -> subprocess.Popen | None:
    frontend_dir = Path("frontend")
    if not (frontend_dir / "node_modules").exists():
        print("Frontend dependencies missing. Run: cd frontend && npm install")
        return None
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
    print("Starting frontend dev server...")
    return subprocess.Popen(
        [npm_cmd, "run", "dev"],
        cwd=frontend_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )


def stream_output(proc: subprocess.Popen, label: str) -> None:
    if not proc.stdout:
        return
    for line in proc.stdout:
        print(f"[{label}] {line.rstrip()}")


def main() -> int:
    print("DataQuery AI Dev Server (uv-first)")
    print("=" * 40)
    procs: list[tuple[str, subprocess.Popen]] = []

    try:
        bp = start_backend()
        if bp:
            procs.append(("BACKEND", bp))
            threading.Thread(target=stream_output, args=(bp, "BACKEND"), daemon=True).start()
            time.sleep(2)

        fp = start_frontend()
        if fp:
            procs.append(("FRONTEND", fp))
            threading.Thread(target=stream_output, args=(fp, "FRONTEND"), daemon=True).start()

        if not procs:
            return 1

        print("\nBackend API: http://127.0.0.1:8000 (docs: /docs)")
        print("Frontend:    http://localhost:5173")
        print("Press Ctrl+C to stop.\n")

        while True:
            time.sleep(1)
            for name, p in procs:
                if p.poll() is not None:
                    print(f"{name} exited with code {p.returncode}")
                    return p.returncode or 1
    except KeyboardInterrupt:
        print("\nShutting down...")
        for _, p in procs:
            try:
                p.terminate()
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        return 0


if __name__ == "__main__":
    sys.exit(main())
