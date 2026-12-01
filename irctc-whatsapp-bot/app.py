#!/usr/bin/env python3
"""Single-command launcher for the IRCTC Tourism AI WhatsApp Chatbot.

Usage:
    python app.py [--mock] [--no-browser]
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import List, Optional

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"

BACKEND_HOST = "127.0.0.1"
BACKEND_PORT = 8000
FRONTEND_PORT = 5173
BACKEND_READY_URL = f"http://{BACKEND_HOST}:{BACKEND_PORT}/docs"
FRONTEND_URL = f"http://localhost:{FRONTEND_PORT}"


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """Return True if a TCP port is already bound."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def find_backend_python() -> Path:
    """Locate the backend virtual environment Python executable."""
    if os.name == "nt":
        venv_python = BACKEND_DIR / "venv" / "Scripts" / "python.exe"
    else:
        venv_python = BACKEND_DIR / "venv" / "bin" / "python"

    if venv_python.exists():
        return venv_python
    return Path(sys.executable)


def find_npm_executable() -> Optional[str]:
    """Locate npm executable cleanly on Windows and POSIX."""
    if os.name == "nt":
        return shutil.which("npm.cmd") or shutil.which("npm")
    return shutil.which("npm")


def check_prerequisites() -> None:
    """Verify required directories, Python modules, Node/npm, and free ports."""
    if not BACKEND_DIR.is_dir() or not (BACKEND_DIR / "app" / "main.py").is_file():
        raise RuntimeError(f"Backend directory not found at {BACKEND_DIR}")

    if not FRONTEND_DIR.is_dir() or not (FRONTEND_DIR / "package.json").is_file():
        raise RuntimeError(f"Frontend directory not found at {FRONTEND_DIR}")

    py_exe = find_backend_python()
    check_uvicorn = subprocess.run(
        [str(py_exe), "-c", "import uvicorn, fastapi"],
        cwd=str(BACKEND_DIR),
        capture_output=True,
        text=True,
    )
    if check_uvicorn.returncode != 0:
        raise RuntimeError(
            "Missing backend Python dependencies (uvicorn/fastapi).\n"
            f"Run: cd \"{BACKEND_DIR}\" && \"{py_exe}\" -m pip install -r requirements.txt"
        )

    npm_cmd = find_npm_executable()
    if not npm_cmd:
        raise RuntimeError(
            "Node.js / npm was not found on PATH. Install Node.js 18+ from https://nodejs.org/"
        )

    if not (FRONTEND_DIR / "node_modules").is_dir():
        raise RuntimeError(
            "Frontend dependencies are not installed (missing frontend/node_modules).\n"
            f"Run: cd \"{FRONTEND_DIR}\" && npm install"
        )

    if is_port_in_use(BACKEND_PORT, BACKEND_HOST):
        raise RuntimeError(
            f"Port {BACKEND_PORT} is already in use. Stop the existing backend process before running app.py."
        )

    if is_port_in_use(FRONTEND_PORT, "127.0.0.1"):
        raise RuntimeError(
            f"Port {FRONTEND_PORT} is already in use. Stop the existing frontend process before running app.py."
        )


def stream_output(pipe, prefix: str) -> None:
    """Stream child process stdout/stderr lines to the terminal."""
    try:
        for line in iter(pipe.readline, ""):
            if line:
                print(f"[{prefix}] {line.rstrip()}", flush=True)
    except Exception:
        pass
    finally:
        try:
            pipe.close()
        except Exception:
            pass


def wait_for_http(url: str, proc: subprocess.Popen, name: str, timeout: float = 45.0) -> None:
    """Poll an HTTP endpoint until it responds or timeout/process exit occurs."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"{name} exited unexpectedly with code {proc.returncode}.")
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=2) as resp:
                if resp.status < 500:
                    return
        except urllib.error.HTTPError as err:
            if err.code < 500:
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {name} at {url}")


def terminate_process_tree(proc: subprocess.Popen, name: str) -> None:
    """Cleanly terminate a subprocess and its children on Windows or POSIX."""
    if proc.poll() is not None:
        return
    print(f"[LAUNCHER] Stopping {name} (PID {proc.pid})...", flush=True)
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                check=False,
            )
        else:
            proc.terminate()
            proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch IRCTC Tourism Chatbot & Chat UI")
    parser.add_argument("--no-browser", action="store_true", help="Do not open the browser automatically")
    parser.add_argument("--mock", action="store_true", help="Force MOCK_MODE=true for local offline usage")
    args = parser.parse_args()

    print("=" * 64, flush=True)
    print("  IRCTC Tourism AI WhatsApp Chatbot — Launcher", flush=True)
    print("=" * 64, flush=True)

    try:
        check_prerequisites()
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr, flush=True)
        return 1

    py_exe = find_backend_python()
    npm_cmd = find_npm_executable()
    assert npm_cmd is not None

    backend_env = os.environ.copy()
    backend_env["PYTHONPATH"] = str(BACKEND_DIR)
    backend_env["PYTHONUNBUFFERED"] = "1"
    if args.mock:
        backend_env["MOCK_MODE"] = "true"
        backend_env["CRAWLER_ENABLED"] = "false"
        backend_env["WHATSAPP_ENABLED"] = "false"

    frontend_env = os.environ.copy()
    frontend_env["BROWSER"] = "none"

    processes: List[tuple[str, subprocess.Popen]] = []

    def shutdown_all() -> None:
        for proc_name, proc in reversed(processes):
            terminate_process_tree(proc, proc_name)

    def handle_signal(signum, _frame) -> None:
        print(f"\n[LAUNCHER] Received signal {signum}, shutting down...", flush=True)
        shutdown_all()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_signal)

    try:
        # 1. Start Backend
        print(f"[LAUNCHER] Starting FastAPI backend on http://{BACKEND_HOST}:{BACKEND_PORT} ...", flush=True)
        backend_proc = subprocess.Popen(
            [
                str(py_exe),
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                BACKEND_HOST,
                "--port",
                str(BACKEND_PORT),
            ],
            cwd=str(BACKEND_DIR),
            env=backend_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        processes.append(("Backend", backend_proc))
        threading.Thread(target=stream_output, args=(backend_proc.stdout, "BACKEND"), daemon=True).start()

        wait_for_http(BACKEND_READY_URL, backend_proc, "Backend")
        print(f"[LAUNCHER] Backend is ready at http://localhost:{BACKEND_PORT}", flush=True)

        # 2. Start Frontend
        print(f"[LAUNCHER] Starting Vite frontend on {FRONTEND_URL} ...", flush=True)
        frontend_proc = subprocess.Popen(
            [npm_cmd, "run", "dev", "--", "--port", str(FRONTEND_PORT)],
            cwd=str(FRONTEND_DIR),
            env=frontend_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        processes.append(("Frontend", frontend_proc))
        threading.Thread(target=stream_output, args=(frontend_proc.stdout, "FRONTEND"), daemon=True).start()

        wait_for_http(FRONTEND_URL, frontend_proc, "Frontend")
        print(f"[LAUNCHER] Frontend is ready at {FRONTEND_URL}", flush=True)

        # 3. Open Browser
        if not args.no_browser:
            print(f"[LAUNCHER] Opening {FRONTEND_URL} in default browser...", flush=True)
            webbrowser.open(FRONTEND_URL)

        print("-" * 64, flush=True)
        print(f"  Chat UI:  {FRONTEND_URL}", flush=True)
        print(f"  API Docs: http://localhost:{BACKEND_PORT}/docs", flush=True)
        print("  Press Ctrl+C to stop all services.", flush=True)
        print("-" * 64, flush=True)

        while True:
            for proc_name, proc in processes:
                code = proc.poll()
                if code is not None:
                    raise RuntimeError(f"{proc_name} stopped unexpectedly with exit code {code}")
            time.sleep(1.0)

    except KeyboardInterrupt:
        print("\n[LAUNCHER] KeyboardInterrupt received, shutting down...", flush=True)
        shutdown_all()
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr, flush=True)
        shutdown_all()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
