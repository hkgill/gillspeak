"""Start gillspeakd and the menu bar app on macOS."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from . import paths


def menu_source() -> Path:
    return Path(__file__).resolve().parent / "macos" / "GillspeakMenu.swift"


def menu_binary() -> Path:
    src = menu_source()
    if not src.is_file():
        raise SystemExit(f"menu source missing: {src}")
    if shutil.which("swiftc") is None:
        raise SystemExit("swiftc is not installed. Install the Xcode command line tools, then run `gillspeak mac` again.")
    out = paths.cache_dir() / "gillspeak-menu"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        subprocess.run(["swiftc", "-O", "-o", str(out), str(src)], check=True)
    return out


def _daemon_up(sock: Path) -> bool:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            s.connect(str(sock))
        return True
    except OSError:
        return False


def ensure_daemon() -> None:
    sock = paths.socket_path()
    if _daemon_up(sock):
        return
    sock.parent.mkdir(parents=True, exist_ok=True)
    log_path = paths.cache_dir() / "gillspeakd.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "ab")  # noqa: SIM115 — the daemon inherits this and keeps it for its lifetime
    subprocess.Popen(
        [sys.executable, "-m", "gillspeak.daemon"],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=log,
    )
    for _ in range(50):
        if _daemon_up(sock):
            return
        time.sleep(0.1)
    print(f"gillspeakd is still starting. Log: {log_path}", file=sys.stderr)


def launch() -> int:
    if sys.platform != "darwin":
        print("gillspeak mac is the macOS menu bar app.", file=sys.stderr)
        return 1
    binary = menu_binary()
    ensure_daemon()
    env = os.environ.copy()
    env["GILLSPEAK_PYTHON"] = sys.executable
    env["GILLSPEAK_SOCKET"] = str(paths.socket_path())
    subprocess.Popen([str(binary)], env=env, start_new_session=True, stdin=subprocess.DEVNULL)
    print("gillspeak is in the menu bar. Hold Right Control and Right Option to dictate.")
    return 0
