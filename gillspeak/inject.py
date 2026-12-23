"""Put text at the cursor: clipboard + synthetic paste chord (Wayland: wl-clipboard + ydotool)."""

from __future__ import annotations

import asyncio
import ctypes
import fnmatch
import json
import logging
import os
import sys
from pathlib import Path
from typing import Protocol

from .config import InjectConfig

log = logging.getLogger(__name__)

# Linux input keycodes: KEY_LEFTCTRL=29, KEY_LEFTSHIFT=42, KEY_V=47
CHORD_KEYS = {
    "ctrl+v": ["29:1", "47:1", "47:0", "29:0"],
    "ctrl+shift+v": ["29:1", "42:1", "47:1", "47:0", "42:0", "29:0"],
}
# The config keeps the Linux chord names. On Mac, ctrl+v is the paste shortcut, which is Command-V.
MAC_PASTE = {
    "ctrl+v": ("command", "v"),
    "ctrl+shift+v": ("command", "shift", "v"),
}
_VK_V = 0x09  # where V is on QWERTY, AZERTY, QWERTZ…
_FLAG_COMMAND = 0x100000
_FLAG_SHIFT = 0x20000
TYPE_MAX_CHARS = 200
TEXT_MIME_HINTS = ("text/", "UTF8_STRING", "STRING", "TEXT")


class InjectError(Exception):
    """copied=True means the text is on the clipboard even though the paste failed."""

    def __init__(self, message: str, *, copied: bool, kind: str = "error"):
        super().__init__(message)
        self.copied = copied
        self.kind = kind


class Injector(Protocol):
    async def insert(self, text: str, chord: str | None = None) -> None: ...

    async def copy(self, text: str) -> None: ...


async def run(
    argv: list[str], stdin: bytes | None = None, *, capture: bool = True, timeout: float = 3.0, env: dict[str, str] | None = None
) -> tuple[int, bytes, bytes]:
    """Run a helper. capture=False for tools that fork a clipboard server (wl-copy, xclip):
    a forked child would keep our pipes open and we'd wait forever."""
    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE if capture else asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE if capture else asyncio.subprocess.DEVNULL,
        env=env,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(stdin), timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        raise
    return proc.returncode or 0, out or b"", err or b""


SETUP_SOCKET = Path("/run/ydotoold/socket")  # what scripts/setup-fedora.sh configures


def ydotool_socket() -> Path:
    env = os.environ.get("YDOTOOL_SOCKET")
    if env:
        return Path(env)
    candidates = [SETUP_SOCKET]
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        candidates.append(Path(runtime) / ".ydotool_socket")
    for c in candidates:
        if c.exists():
            return c
    return Path("/tmp/.ydotool_socket")  # ydotoold's built-in default


def is_typeable(text: str) -> bool:
    return len(text) < TYPE_MAX_CHARS and text.isascii() and "\n" not in text and "\t" not in text


class _ClipboardInjector:
    def __init__(self, cfg: InjectConfig):
        self.cfg = cfg
        self._restore_task: asyncio.Task[None] | None = None

    async def _get_clipboard(self) -> str | None:
        raise NotImplementedError

    async def copy(self, text: str) -> None:
        raise NotImplementedError

    async def _paste(self, chord: str) -> None:
        raise NotImplementedError

    async def _type(self, text: str) -> bool:
        return False

    async def _app_chord(self) -> str | None:
        return None

    async def _snapshot(self) -> object | None:
        """What to put back after pasting. Plain text here; the Mac keeps every type (images, files)."""
        return await self._get_clipboard()

    async def _put_back(self, previous: object) -> None:
        assert isinstance(previous, str)
        await self.copy(previous)

    async def _copy_for_paste(self, text: str) -> None:
        """Copy text that is pasted and then replaced by what was there before."""
        await self.copy(text)

    async def insert(self, text: str, chord: str | None = None) -> None:
        chord = chord or await self._app_chord() or self.cfg.paste_chord
        if chord not in CHORD_KEYS:
            raise ValueError(f"unknown chord {chord!r}")
        if self.cfg.method == "type" and is_typeable(text) and await self._type(text):
            return
        if self._restore_task and not self._restore_task.done():
            # A restore from the previous paste is pending; run it now so we save the user's real clipboard.
            await self._restore_task
        previous = await self._snapshot() if self.cfg.restore_clipboard else None
        if previous is not None:
            await self._copy_for_paste(text)
        else:
            await self.copy(text)
        await asyncio.sleep(self.cfg.settle_ms / 1000)
        await self._paste(chord)  # raises InjectError(copied=True)
        if self.cfg.restore_clipboard and previous is not None and previous != text:
            self._restore_task = asyncio.create_task(self._restore(previous, text))

    async def _restore(self, previous: object, ours: str) -> None:
        await asyncio.sleep(self.cfg.restore_delay_ms / 1000)
        try:
            # Only restore if the clipboard still holds our text (the user may have copied something since).
            if await self._get_clipboard() == ours:
                await self._put_back(previous)
        except Exception as e:
            log.debug("clipboard restore failed: %s", e)


class WaylandInjector(_ClipboardInjector):
    async def _get_clipboard(self) -> str | None:
        try:
            code, out, _ = await run(["wl-paste", "--list-types"], timeout=1.0)
            if code != 0 or not any(t.startswith(TEXT_MIME_HINTS) for t in out.decode(errors="replace").split()):
                return None
            code, out, _ = await run(["wl-paste", "--no-newline", "--type", "text"], timeout=1.0)
            return out.decode("utf-8") if code == 0 else None
        except (TimeoutError, OSError, UnicodeDecodeError):
            return None

    async def copy(self, text: str) -> None:
        try:
            code, _, _ = await run(["wl-copy", "--type", "text/plain;charset=utf-8"], stdin=text.encode("utf-8"), capture=False)
        except (TimeoutError, OSError) as e:
            raise InjectError(f"wl-copy failed: {e}", copied=False, kind="clipboard") from e
        if code != 0:
            raise InjectError(f"wl-copy exited {code}", copied=False, kind="clipboard")

    async def _ydotool(self, args: list[str], stdin: bytes | None = None) -> None:
        sock = ydotool_socket()
        if not sock.exists():
            raise InjectError(f"ydotool socket {sock} not found", copied=True, kind="ydotool")
        try:
            code, _, err = await run(["ydotool", *args], stdin=stdin, env={**os.environ, "YDOTOOL_SOCKET": str(sock)})
        except (TimeoutError, OSError) as e:
            raise InjectError(f"ydotool failed: {e}", copied=True, kind="ydotool") from e
        msg = err.decode(errors="replace")
        if code != 0 or "failed to connect" in msg.lower():
            raise InjectError(f"ydotool: {msg.strip() or f'exit {code}'}", copied=True, kind="ydotool")

    async def _app_chord(self) -> str | None:
        """On Hyprland the focused app can have its own paste chord; terminals differ from everything else."""
        if not self.cfg.app_chords or not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
            return None
        try:
            code, out, _ = await run(["hyprctl", "activewindow", "-j"], timeout=0.5)
            window = json.loads(out) if code == 0 else None
        except (TimeoutError, OSError, ValueError) as e:
            log.debug("cannot read the focused window: %s", e)
            return None
        app = str(window.get("class", "")).lower() if isinstance(window, dict) else ""
        for pattern, app_chord in self.cfg.app_chords.items():
            if app and fnmatch.fnmatchcase(app, pattern.lower()):
                return app_chord
        return None

    async def _paste(self, chord: str) -> None:
        await self._ydotool(["key", *CHORD_KEYS[chord]])

    async def _type(self, text: str) -> bool:
        try:
            await self._ydotool(["type", "--key-delay", "2", "--file", "-"], stdin=text.encode())
            return True
        except InjectError as e:
            log.info("type failed (%s); falling back to paste", e)
            return False


def command_v_keycode() -> int:
    """The key that types "v" while Command is held, in the current keyboard layout.

    Dvorak moves V; "Dvorak - QWERTY ⌘" puts it back under Command. Falls back to the QWERTY key.
    Call it on the main thread: the input source APIs expect that.
    """
    if sys.platform != "darwin":
        return _VK_V
    try:
        hit = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/Carbon.framework/Frameworks/HIToolbox.framework/HIToolbox")
        cf = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cs = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreServices.framework/CoreServices")
        hit.TISCopyCurrentASCIICapableKeyboardLayoutInputSource.restype = ctypes.c_void_p
        hit.TISGetInputSourceProperty.restype = ctypes.c_void_p
        hit.TISGetInputSourceProperty.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        hit.LMGetKbdType.restype = ctypes.c_uint8
        cf.CFDataGetBytePtr.restype = ctypes.c_void_p
        cf.CFDataGetBytePtr.argtypes = [ctypes.c_void_p]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        cs.UCKeyTranslate.restype = ctypes.c_int32
        cs.UCKeyTranslate.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32), ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p,
        ]
        prop = ctypes.c_void_p.in_dll(hit, "kTISPropertyUnicodeKeyLayoutData")
        source = hit.TISCopyCurrentASCIICapableKeyboardLayoutInputSource()
        if not source:
            return _VK_V
        try:
            data = hit.TISGetInputSourceProperty(source, prop)
            layout = cf.CFDataGetBytePtr(data) if data else None
            if not layout:
                return _VK_V
            kbd = hit.LMGetKbdType()
            chars = (ctypes.c_uint16 * 4)()

            def typed(code: int) -> str:
                dead, length = ctypes.c_uint32(0), ctypes.c_ulong(0)
                # kUCKeyActionDisplay, Command held ((cmdKey >> 8) & 0xFF), no dead keys
                status = cs.UCKeyTranslate(layout, code, 3, 1, kbd, 1, ctypes.byref(dead), 4, ctypes.byref(length), chars)
                return "" if status else "".join(chr(c) for c in chars[: length.value]).lower()

            if typed(_VK_V) == "v":
                return _VK_V
            return next((code for code in range(128) if typed(code) == "v"), _VK_V)
        finally:
            cf.CFRelease(source)
    except (OSError, AttributeError, ValueError) as e:
        log.debug("keyboard layout lookup failed: %s", e)
        return _VK_V


def post_command_chord(keys: tuple[str, ...], keycode: int = _VK_V) -> None:
    """Post V with Command (and Shift, when asked). Needs Accessibility permission."""
    if sys.platform != "darwin":
        raise OSError("Command-V is only posted on macOS")
    flags = 0
    if "command" in keys:
        flags |= _FLAG_COMMAND
    if "shift" in keys:
        flags |= _FLAG_SHIFT
    cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cf = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    down = cg.CGEventCreateKeyboardEvent(None, keycode, True)
    up = cg.CGEventCreateKeyboardEvent(None, keycode, False)
    if not down or not up:
        raise OSError("could not create the paste key event")
    try:
        cg.CGEventSetFlags(down, flags)
        cg.CGEventSetFlags(up, flags)
        cg.CGEventPost(0, down)  # kCGHIDEventTap
        cg.CGEventPost(0, up)
    finally:
        cf.CFRelease(down)
        cf.CFRelease(up)


def _utf8_env() -> dict[str, str]:
    """pbcopy and pbpaste pick their text encoding from the locale. Started outside a terminal
    (for example at login) there may be none, and accented letters or emoji come out garbled."""
    return {**os.environ, "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"}


def mac_helper() -> str | None:
    """gillspeak.app's own binary, which can save and restore the whole clipboard.

    gillspeak.app passes its path in GILLSPEAK_HELPER; otherwise use the copy `gillspeak mac` built.
    """
    env = os.environ.get("GILLSPEAK_HELPER")
    if env and os.access(env, os.X_OK):
        return env
    from .paths import cache_dir

    built = cache_dir() / "gillspeak-menu"
    return str(built) if os.access(built, os.X_OK) else None


class MacInjector(_ClipboardInjector):
    def __init__(self, cfg: InjectConfig, poster=post_command_chord, find_keycode=command_v_keycode, helper=mac_helper):
        super().__init__(cfg)
        self._poster = poster
        self._find_keycode = find_keycode
        self._helper = helper

    async def _snapshot(self) -> object | None:
        helper = self._helper()
        if helper is None:
            return await self._get_clipboard()
        try:
            code, out, _ = await run([helper, "clip-save"])
        except (TimeoutError, OSError) as e:
            code, out = -1, b""
            log.debug("clip-save failed: %s", e)
        if code == 0 and out:
            return out
        if code == 3:
            return None  # empty: nothing to put back
        # Refusing to paste would lose the dictation to protect the clipboard; keep at least its text.
        log.warning("could not save the whole clipboard before pasting; only its text comes back")
        return await self._get_clipboard()

    async def _put_back(self, previous: object) -> None:
        helper = self._helper()
        if isinstance(previous, bytes) and helper is not None:
            code, _, err = await run([helper, "clip-restore"], stdin=previous)
            if code != 0:
                log.debug("clip-restore exited %s: %s", code, err.decode(errors="replace").strip())
            return
        if isinstance(previous, str):
            await self.copy(previous)

    async def _copy_for_paste(self, text: str) -> None:
        helper = self._helper()
        if helper is None:
            await self.copy(text)
            return
        try:
            # Transient: clipboard managers skip text that is about to be replaced.
            code, _, err = await run([helper, "clip-set", "--transient"], stdin=text.encode("utf-8"))
        except (TimeoutError, OSError) as e:
            raise InjectError(f"clipboard helper failed: {e}", copied=False, kind="clipboard") from e
        if code != 0:
            raise InjectError(err.decode(errors="replace").strip() or f"clip-set exited {code}", copied=False, kind="clipboard")

    async def _get_clipboard(self) -> str | None:
        try:
            code, out, _ = await run(["pbpaste"], timeout=1.0, env=_utf8_env())
        except (TimeoutError, OSError):
            return None
        if code != 0 or not out:
            # Empty also means an image or a file is on the clipboard: pbpaste only reads text.
            # Returning None leaves it alone instead of "restoring" an empty string over it.
            return None
        try:
            return out.decode("utf-8")
        except UnicodeDecodeError:
            return None

    async def copy(self, text: str) -> None:
        try:
            code, _, err = await run(["pbcopy"], stdin=text.encode("utf-8"), env=_utf8_env())
        except (TimeoutError, OSError) as e:
            raise InjectError(f"pbcopy failed: {e}", copied=False, kind="clipboard") from e
        if code != 0:
            raise InjectError(err.decode(errors="replace").strip() or f"pbcopy exited {code}", copied=False, kind="clipboard")

    async def _paste(self, chord: str) -> None:
        keys = MAC_PASTE.get(chord)
        if keys is None:
            raise InjectError(f"unknown chord {chord!r}", copied=True, kind="paste")
        code = self._find_keycode()  # here, on the event loop's (main) thread; the layout can change any time
        try:
            await asyncio.to_thread(self._poster, keys, code)
        except OSError as e:
            raise InjectError(f"could not press ⌘V: {e}", copied=True, kind="paste") from e


class X11Injector(_ClipboardInjector):
    async def _get_clipboard(self) -> str | None:
        try:
            code, out, _ = await run(["xclip", "-selection", "clipboard", "-o", "-t", "UTF8_STRING"], timeout=1.0)
            return out.decode("utf-8") if code == 0 else None
        except (TimeoutError, OSError, UnicodeDecodeError):
            return None

    async def copy(self, text: str) -> None:
        try:
            code, _, _ = await run(["xclip", "-selection", "clipboard", "-i"], stdin=text.encode("utf-8"), capture=False)
        except (TimeoutError, OSError) as e:
            raise InjectError(f"xclip failed: {e}", copied=False, kind="clipboard") from e
        if code != 0:
            raise InjectError(f"xclip exited {code}", copied=False, kind="clipboard")

    async def _paste(self, chord: str) -> None:
        try:
            code, _, err = await run(["xdotool", "key", "--clearmodifiers", chord])
        except (TimeoutError, OSError) as e:
            raise InjectError(f"xdotool failed: {e}", copied=True, kind="xdotool") from e
        if code != 0:
            raise InjectError(f"xdotool: {err.decode(errors='replace').strip()}", copied=True, kind="xdotool")

    async def _type(self, text: str) -> bool:
        code, _, _ = await run(["xdotool", "type", "--clearmodifiers", "--delay", "2", "--file", "-"], stdin=text.encode())
        return code == 0


def session_type() -> str:
    st = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if st in ("wayland", "x11"):
        return st
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    if sys.platform == "darwin":
        return "macos"
    if os.environ.get("DISPLAY"):
        return "x11"
    return "wayland"


def make_injector(cfg: InjectConfig) -> _ClipboardInjector:
    st = session_type()
    if st == "macos":
        return MacInjector(cfg)
    if st == "x11":
        return X11Injector(cfg)
    return WaylandInjector(cfg)
