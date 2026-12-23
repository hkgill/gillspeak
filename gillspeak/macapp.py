"""Build and open gillspeak.app, the macOS menu bar app that runs gillspeakd."""

from __future__ import annotations

import hashlib
import json
import os
import plistlib
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from . import __version__, paths

APP_ID = "io.github.hkgill.gillspeak"
# The app passes these folder locations on to gillspeakd: opened from Finder or at login, it gets no
# shell environment. Never secrets: an API key stays in the keyring or ~/.config/gillspeak/env.
PASSED_ENV = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME")


def menu_source() -> Path:
    return Path(__file__).resolve().parent / "macos" / "GillspeakMenu.swift"


def app_path() -> Path:
    return Path.home() / "Applications" / "gillspeak.app"


def log_path() -> Path:
    return Path.home() / "Library" / "Logs" / "gillspeak" / "gillspeakd.log"


def menu_binary() -> Path:
    src = menu_source()
    if not src.is_file():
        raise SystemExit(f"menu source missing: {src}")
    out = paths.cache_dir() / "gillspeak-menu"
    built_from = paths.cache_dir() / "gillspeak-menu.source"
    source = hashlib.sha256(src.read_bytes()).hexdigest()  # not the file times: those depend on how it was installed
    if out.exists() and built_from.exists() and built_from.read_text() == source:
        return out
    if not has_developer_tools():
        raise SystemExit(
            "gillspeak.app is built on this Mac, which needs Apple's command line tools. "
            "Run `xcode-select --install`, then `gillspeak mac` again."
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    fresh = out.with_name("gillspeak-menu.new")
    if subprocess.run(["xcrun", "swiftc", "-O", "-o", str(fresh), str(src)]).returncode != 0:
        raise SystemExit("gillspeak.app could not be built; the compiler's message is above.")
    fresh.replace(out)  # never write into a binary that may be running: macOS kills it
    built_from.write_text(source)
    return out


def has_developer_tools() -> bool:
    """/usr/bin/swiftc is on every Mac, but without the tools it only offers to install them."""
    try:
        return subprocess.run(["xcode-select", "-p"], capture_output=True).returncode == 0
    except OSError:
        return False


def info_plist() -> dict[str, object]:
    return {
        "CFBundleIdentifier": APP_ID,
        "CFBundleName": "gillspeak",
        "CFBundleDisplayName": "gillspeak",
        "CFBundleExecutable": "gillspeak",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": __version__,
        "CFBundleVersion": __version__,
        "LSMinimumSystemVersion": "13.0",
        "LSUIElement": True,  # menu bar only: no Dock icon
        "NSMicrophoneUsageDescription": "gillspeak listens while you hold the dictation key, and turns your speech into text on this Mac.",
        "NSAppleEventsUsageDescription": "gillspeak pauses Music or Spotify while you dictate, and resumes it afterwards.",
    }


def launch_info() -> dict[str, str]:
    """Read by the app: the Python that runs gillspeakd, its log, its socket, and the environment it needs."""
    info = {"python": sys.executable, "log": str(log_path()), "socket": str(paths.socket_path())}
    for var in PASSED_ENV:
        if os.environ.get(var):
            info[f"env.{var}"] = os.environ[var]
    return info


def build_app() -> Path:
    """Put the app together in ~/Applications and sign it (ad hoc), only when something changed.

    Re-signing changes the app's identity, and macOS then asks for Accessibility again.
    The new app replaces the old one whole, so a failed build leaves the old one working.
    """
    binary = menu_binary().read_bytes()
    plist = plistlib.dumps(info_plist())
    launch = json.dumps(launch_info(), indent=2).encode()
    stamp = hashlib.sha256(binary + plist + launch).hexdigest()
    app = app_path()
    stamp_file = paths.cache_dir() / "gillspeak-app.stamp"
    exe = app / "Contents" / "MacOS" / "gillspeak"
    if exe.exists() and stamp_file.exists() and stamp_file.read_text() == stamp:
        return app
    replacing = app.exists()
    app.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=app.parent, prefix=".gillspeak-") as tmp:
        new = Path(tmp) / app.name
        contents = new / "Contents"
        for path, data in (
            (contents / "MacOS" / "gillspeak", binary),
            (contents / "Info.plist", plist),
            (contents / "Resources" / "launch.json", launch),
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (contents / "MacOS" / "gillspeak").chmod(0o755)
        subprocess.run(["codesign", "--force", "--sign", "-", "--identifier", APP_ID, str(new)], check=True, capture_output=True)
        if replacing:
            app.rename(Path(tmp) / "old.app")
        new.rename(app)
    stamp_file.parent.mkdir(parents=True, exist_ok=True)
    stamp_file.write_text(stamp)
    if replacing:
        # The old permission is for the old signature: System Settings would show it switched on while it does nothing.
        subprocess.run(["tccutil", "reset", "Accessibility", APP_ID], capture_output=True)
        print("gillspeak.app changed, so macOS asks for Accessibility again.")
    return app


def _app_pids() -> list[int]:
    """The running menu bar app: its path with no arguments, so not the clipboard helper."""
    exe = app_path() / "Contents" / "MacOS" / "gillspeak"
    try:
        p = subprocess.run(["pgrep", "-U", str(os.getuid()), "-f", f"^{re.escape(str(exe))}$"], capture_output=True, text=True)
    except OSError:
        return []
    return [int(pid) for pid in p.stdout.split()]


def _wait(done: Callable[[], bool], seconds: float) -> bool:
    end = time.monotonic() + seconds
    while not done():
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def quit_running() -> bool:
    """Quit the app and gillspeakd, so the new versions start. False: gillspeakd is still running."""
    for pid in _app_pids():
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            continue
    _wait(lambda: not _app_pids(), 5)
    sock = paths.socket_path()
    if _daemon_up(sock):  # started from a terminal, or left behind by an app that was forced to quit
        from .cli import send

        try:
            send({"cmd": "quit"})
        except (OSError, ValueError):
            pass
    return _wait(lambda: not _daemon_up(sock), 10)  # it finishes loading the model first


def _model_missing() -> bool:
    try:
        from .config import load
        from .models import MODELS, model_files

        cfg = load()
        specs = [MODELS[name] for name in ("silero-vad", cfg.asr.engine) if name in MODELS]
        return not all(p.exists() for spec in specs for p in model_files(spec, cfg.asr.model_path).values())
    except Exception:
        return False  # a broken config is reported by gillspeakd and `gillspeak doctor`


def _daemon_up(sock: Path) -> bool:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            s.connect(str(sock))
        return True
    except OSError:
        return False


def _keys_hint() -> str:
    try:
        from .config import load

        keys = load().hotkey.mac_keys
    except Exception:
        keys = ["fn", "right_control+right_option"]
    names = [k.replace("_", " ").replace("+", " + ").replace("fn", "Fn (🌐)") for k in keys]
    return " or ".join(names) if names else "a mouse side button"


def launch() -> int:
    if sys.platform != "darwin":
        print("gillspeak mac is the macOS menu bar app.", file=sys.stderr)
        return 1
    menu_binary()  # the slow part, and the one that can fail: do it before quitting the app that works
    if not quit_running():
        print(
            "Note: gillspeakd is still running and keeps the permissions of whatever started it. "
            "Stop it, then run `gillspeak mac` again.",
            file=sys.stderr,
        )
    try:
        app = build_app()
    except (OSError, subprocess.CalledProcessError) as e:
        if app_path().exists():  # the old one is untouched, and was just quit: bring it back
            subprocess.run(["open", str(app_path())])
        raise SystemExit(f"gillspeak.app could not be put together: {e}") from e
    subprocess.run(["open", str(app)], check=True)
    print(f"gillspeak is in the menu bar ({app}). Hold {_keys_hint()} to dictate.")
    if _model_missing():
        print("The speech model is not here yet: run `gillspeak download-models`, then `gillspeak mac` again (or use the menu).")
    print("First run: allow the microphone and Accessibility for gillspeak when macOS asks. Menu → Open at Login starts it with your Mac.")
    return 0
