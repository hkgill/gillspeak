"""Pause whatever is playing while you dictate, then resume only what was paused here (MPRIS over gdbus)."""

from __future__ import annotations

import asyncio
import logging
import re
import sys
from pathlib import Path
from typing import Any

from .inject import run

log = logging.getLogger(__name__)

OBJECT_PATH = "/org/mpris/MediaPlayer2"
PLAYER_INTERFACE = "org.mpris.MediaPlayer2.Player"
_PLAYER_NAME = re.compile(r"'(org\.mpris\.MediaPlayer2\.[^']+)'")
TIMEOUT_S = 1.0


class MediaPauser:
    """Never raises: a player that misbehaves must not get in the way of dictation."""

    def __init__(self, enabled: bool = True, runner: Any = run):
        self.enabled = enabled
        self._run = runner
        self._paused: list[str] = []
        self._lock = asyncio.Lock()  # a quick stop must wait for the pause that is still running

    async def _gdbus(self, dest: str, path: str, method: str, *args: str) -> str | None:
        argv = ["gdbus", "call", "--session", "--dest", dest, "--object-path", path, "--method", method, *args]
        try:
            code, out, _ = await self._run(argv, timeout=TIMEOUT_S)
        except (TimeoutError, OSError) as e:
            log.debug("gdbus %s failed: %s", method, e)
            return None
        return out.decode(errors="replace") if code == 0 else None

    async def _players(self) -> list[str]:
        out = await self._gdbus("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus.ListNames")
        return _PLAYER_NAME.findall(out) if out else []

    async def _is_playing(self, player: str) -> bool:
        out = await self._gdbus(player, OBJECT_PATH, "org.freedesktop.DBus.Properties.Get", PLAYER_INTERFACE, "PlaybackStatus")
        return out is not None and "'Playing'" in out

    async def pause(self) -> None:
        if not self.enabled:
            return
        async with self._lock:
            for player in await self._players():
                if await self._is_playing(player) and await self._gdbus(player, OBJECT_PATH, f"{PLAYER_INTERFACE}.Pause") is not None:
                    self._paused.append(player)

    async def resume(self) -> None:
        async with self._lock:
            players, self._paused = self._paused, []
            for player in players:
                await self._gdbus(player, OBJECT_PATH, f"{PLAYER_INTERFACE}.Play")


APP_FOLDERS = (Path("/Applications"), Path("/System/Applications"), Path.home() / "Applications")


def _installed(app: str) -> bool:
    """Scripting an app that is not installed makes macOS ask "Where is Spotify?"."""
    return any((folder / f"{app}.app").is_dir() for folder in APP_FOLDERS)


class MacMediaPauser:
    """Pause Music and Spotify while dictating, then resume only what was paused. Never raises.

    One script per app, and only for apps that are running: `application "X" is running`
    neither launches the app nor needs the System Events permission.
    """

    APPS = ("Music", "Spotify")

    def __init__(self, enabled: bool = True, runner: Any = run, installed: Any = _installed):
        self.enabled = enabled
        self._run = runner
        self._installed = installed
        self._paused: list[str] = []
        self._lock = asyncio.Lock()

    async def _osa(self, script: str) -> str | None:
        try:
            code, out, _ = await self._run(["osascript", "-e", script], timeout=TIMEOUT_S)
        except (TimeoutError, OSError) as e:
            log.debug("osascript failed: %s", e)
            return None
        return out.decode(errors="replace") if code == 0 else None

    async def _pause_app(self, app: str) -> bool:
        script = (
            f'if application "{app}" is running then\n'
            f'  tell application "{app}"\n'
            "    if player state is playing then\n"
            "      pause\n"
            '      return "paused"\n'
            "    end if\n"
            "  end tell\n"
            "end if\n"
            'return ""'
        )
        out = await self._osa(script)
        return out is not None and out.strip() == "paused"

    async def pause(self) -> None:
        if not self.enabled:
            return
        async with self._lock:
            apps = [app for app in self.APPS if self._installed(app)]
            paused = await asyncio.gather(*(self._pause_app(app) for app in apps))
            self._paused.extend(app for app, did in zip(apps, paused, strict=True) if did)

    async def resume(self) -> None:
        async with self._lock:
            apps, self._paused = self._paused, []
            for app in apps:
                # Don't reopen an app the user quit while dictating.
                await self._osa(f'if application "{app}" is running then tell application "{app}" to play')


def make_pauser(enabled: bool = True) -> MediaPauser | MacMediaPauser:
    if sys.platform == "darwin":
        return MacMediaPauser(enabled)
    return MediaPauser(enabled)
