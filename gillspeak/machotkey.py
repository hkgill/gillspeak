"""Hold Fn (🌐), or Right Control + Right Option, to dictate. The same events gillspeak-keyd emits on Linux.

Which keys is hotkey.mac_keys. The listener does not swallow keyboard keys. A configured mouse button is swallowed, so that
click does not also do what the button usually does. It needs Accessibility permission,
because that is what macOS requires to watch input and to post the paste shortcut.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from .keyd import HoldDetector

log = logging.getLogger("gillspeakd")

RIGHT_CONTROL = 0x3E
RIGHT_OPTION = 0x3D
FN = 0x3F
GLOBE = 0xB3  # some keyboards report the 🌐 key with this code; it is the same key as Fn
# Names for hotkey.mac_keys. Keep in step with config.MAC_KEY_NAMES.
KEY_NAMES = {
    "fn": FN,
    "right_control": RIGHT_CONTROL,
    "left_control": 0x3B,
    "right_option": RIGHT_OPTION,
    "left_option": 0x3A,
    "right_command": 0x36,
    "left_command": 0x37,
    "right_shift": 0x3C,
    "left_shift": 0x38,
}
KEY_DOWN = 10
KEY_UP = 11
FLAGS_CHANGED = 12
LEFT_DOWN, LEFT_UP = 1, 2
RIGHT_DOWN, RIGHT_UP = 3, 4
OTHER_DOWN, OTHER_UP = 25, 26
MOUSE_BUTTON = 3  # kCGMouseEventButtonNumber
TAP_DISABLED = (0xFFFFFFFE, 0xFFFFFFFF)  # timeout, or the user turned the tap off
# Device-dependent bits inside CGEvent flags (IOKit IOLLEvent.h). CGEventGetFlags includes them.
MODIFIER_MASK = {
    0x3E: 0x00002000,  # right control
    0x3B: 0x00000001,  # left control
    0x3D: 0x00000040,  # right option
    0x3A: 0x00000020,  # left option
    0x37: 0x00000008,  # left command
    0x36: 0x00000010,  # right command
    0x38: 0x00000002,  # left shift
    0x3C: 0x00000004,  # right shift
    0x3F: 0x00800000,  # fn
}


def parse_keys(spec: str) -> tuple[int, ...]:
    """"fn" or "right_control+right_option" → key codes."""
    return tuple(KEY_NAMES[name.strip()] for name in spec.split("+"))


def keycode(raw: int) -> int:
    return FN if raw == GLOBE else raw


def event_value(kind: int, keycode: int, flags: int) -> int | None:
    """1 press, 0 release, or None when this event is not a key we track."""
    if kind == KEY_DOWN:
        return 1
    if kind == KEY_UP:
        return 0
    if kind == FLAGS_CHANGED:
        mask = MODIFIER_MASK.get(keycode)
        if mask is None:
            return None
        return 1 if flags & mask else 0
    return None


class MouseTrigger:
    """Hold any configured button to dictate. Press starts immediately; release pastes.

    Button 0 is the left button, 1 is right, 2 is the middle button, and 3 and 4 are
    the side buttons on most mice.
    """

    def __init__(self, buttons: tuple[int, ...] = (3, 4)):
        self.buttons = frozenset(buttons)
        self.held: set[int] = set()
        self.active = False

    def event(self, kind: int, button: int) -> list[str]:
        if button not in self.buttons or kind not in (LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP, OTHER_DOWN, OTHER_UP):
            return []
        if kind in (LEFT_DOWN, RIGHT_DOWN, OTHER_DOWN):
            first = not self.held
            self.held.add(button)
            if first:
                self.active = True
                return ["down", "start"]
            return []
        self.held.discard(button)
        if self.active and not self.held:
            self.active = False
            return ["end", "up"]
        return []

    def swallows(self, kind: int, button: int) -> bool:
        return button in self.buttons and kind in (LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP, OTHER_DOWN, OTHER_UP)


def button_index(kind: int, reported: int | None = None) -> int | None:
    """Which button a mouse event is for. Left and right have their own event types."""
    if kind in (LEFT_DOWN, LEFT_UP):
        return 0
    if kind in (RIGHT_DOWN, RIGHT_UP):
        return 1
    if kind in (OTHER_DOWN, OTHER_UP):
        return reported
    return None


KEY_MASK = (1 << KEY_DOWN) | (1 << KEY_UP) | (1 << FLAGS_CHANGED)


def mouse_mask(buttons: tuple[int, ...]) -> int:
    """Only the mouse event types the configured buttons can produce, so other clicks never reach us."""
    mask = 0
    if 0 in buttons:
        mask |= (1 << LEFT_DOWN) | (1 << LEFT_UP)
    if 1 in buttons:
        mask |= (1 << RIGHT_DOWN) | (1 << RIGHT_UP)
    if any(b >= 2 for b in buttons):
        mask |= (1 << OTHER_DOWN) | (1 << OTHER_UP)
    return mask


def accessibility_trusted() -> bool:
    if sys.platform != "darwin":
        return False
    try:
        app = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    except OSError:
        return False
    app.AXIsProcessTrusted.restype = ctypes.c_bool
    return bool(app.AXIsProcessTrusted())


class HotkeySession:
    """Runs the event tap on a background thread and calls on_event with hold events."""

    def __init__(
        self,
        on_event: Callable[[str], None],
        mouse_buttons: tuple[int, ...] = (3, 4),
        keys: tuple[str, ...] = ("fn", "right_control+right_option"),
        hold_s: float = 0.3,
    ):
        self.on_event = on_event
        self._down: set[object] = set()  # triggers physically held
        self._owner: object | None = None  # the trigger that started the dictation; only it can end it
        self._readable: set[tuple[str, int]] = set()  # keys and buttons macOS has reported as held
        self.mouse_buttons = tuple(mouse_buttons)
        self.keys = tuple(keys)
        self._detectors = [HoldDetector(keys=parse_keys(k), hold_s=hold_s) for k in self.keys]
        self._mouse = MouseTrigger(self.mouse_buttons)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._callback: Any = None
        self._taps: list[tuple[int, int]] = []  # (mach port, run loop source)
        self._runloop: ctypes.c_void_p | None = None
        self._cg: Any = None
        self._cf: Any = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="gillspeak-hotkey", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        cf, loop = self._cf, self._runloop
        if cf is not None and loop:
            cf.CFRunLoopStop(loop)
        if self._thread is not None:
            self._thread.join(timeout=2)

    def _frameworks(self) -> bool:
        if self._cg is not None:
            return True
        try:
            cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            cf = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        except OSError as e:
            log.warning("hold-to-talk unavailable: %s", e)
            return False
        callback_type = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p)
        cg.CGEventTapCreate.restype = ctypes.c_void_p
        cg.CGEventTapCreate.argtypes = [
            ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint64, callback_type, ctypes.c_void_p,
        ]
        cg.CGEventTapEnable.argtypes = [ctypes.c_void_p, ctypes.c_bool]
        cg.CGEventGetIntegerValueField.restype = ctypes.c_int64
        cg.CGEventGetIntegerValueField.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        cg.CGEventGetFlags.restype = ctypes.c_uint64
        cg.CGEventGetFlags.argtypes = [ctypes.c_void_p]
        cg.CGEventSourceKeyState.restype = ctypes.c_bool
        cg.CGEventSourceKeyState.argtypes = [ctypes.c_int32, ctypes.c_uint16]
        cg.CGEventSourceButtonState.restype = ctypes.c_bool
        cg.CGEventSourceButtonState.argtypes = [ctypes.c_int32, ctypes.c_uint32]
        cf.CFMachPortCreateRunLoopSource.restype = ctypes.c_void_p
        cf.CFMachPortCreateRunLoopSource.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long]
        cf.CFRunLoopGetCurrent.restype = ctypes.c_void_p
        cf.CFRunLoopAddSource.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        cf.CFRunLoopRunInMode.restype = ctypes.c_int32
        cf.CFRunLoopRunInMode.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.c_bool]
        cf.CFRunLoopStop.argtypes = [ctypes.c_void_p]
        cf.CFRunLoopRemoveSource.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        cf.CFMachPortInvalidate.argtypes = [ctypes.c_void_p]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        self._callback_type = callback_type
        self._cg, self._cf = cg, cf
        self._mode = ctypes.c_void_p.in_dll(cf, "kCFRunLoopDefaultMode")
        return True

    def _run(self) -> None:
        if not self._frameworks():
            return
        warned = False
        while not self._stop.is_set():
            if not self._install_taps():
                if not warned:  # once, not every 5 s: the log is a file that nothing trims
                    log.warning(
                        "hold-to-talk needs Accessibility permission: System Settings → Privacy & Security → Accessibility, "
                        "then enable gillspeak."
                    )
                    warned = True
                if self._stop.wait(5):
                    return
                continue
            warned = False
            what = [k.replace("_", " ") for k in self.keys]
            if self.mouse_buttons:
                what.append(f"mouse buttons {', '.join(str(b) for b in self.mouse_buttons)}")
            log.info("hold-to-talk on: %s", "; ".join(what) or "nothing configured")
            try:
                self._pump()
            finally:
                self._remove_taps()
                if not self._stop.is_set():  # permission withdrawn; on stop() the daemon cancels the hold itself
                    self._release_missed(everything=True)

    def _add_tap(self, mask: int, listen_only: bool) -> bool:
        # kCGSessionEventTap, kCGHeadInsertEventTap; options 1 = listen only, 0 = may drop events.
        tap = self._cg.CGEventTapCreate(1, 0, 1 if listen_only else 0, ctypes.c_uint64(mask), self._callback, None)
        if not tap:
            return False
        source = self._cf.CFMachPortCreateRunLoopSource(None, tap, 0)
        if not source:
            self._cf.CFMachPortInvalidate(tap)
            self._cf.CFRelease(tap)
            return False
        self._cf.CFRunLoopAddSource(self._runloop, source, self._mode)
        self._cg.CGEventTapEnable(tap, True)
        self._taps.append((tap, source))
        return True

    def _install_taps(self) -> bool:
        if not accessibility_trusted():
            return False
        self._callback = self._callback_type(self._on_tap)
        self._runloop = self._cf.CFRunLoopGetCurrent()
        # Keys are never eaten. With Input Monitoring allowed they are only watched, so typing never
        # waits on Python; with only Accessibility, the tap passes every key straight on. Mouse events
        # reach us only for the configured buttons, so ordinary clicks never go through Python.
        ok = self._add_tap(KEY_MASK, listen_only=self._may_listen())
        mouse = mouse_mask(self.mouse_buttons)
        if ok and mouse:
            ok = self._add_tap(mouse, listen_only=False)
        if not ok:
            self._remove_taps()
        return ok

    def _may_listen(self) -> bool:
        try:
            fn = self._cg.CGPreflightListenEventAccess
        except AttributeError:
            return False
        fn.restype = ctypes.c_bool
        return bool(fn())

    def _remove_taps(self) -> None:
        """Disable and free every tap. A tap left enabled with nobody serving it stalls input."""
        taps, self._taps = self._taps, []
        for tap, source in taps:
            self._cg.CGEventTapEnable(tap, False)
            if self._runloop:
                self._cf.CFRunLoopRemoveSource(self._runloop, source, self._mode)
            self._cf.CFMachPortInvalidate(tap)
            self._cf.CFRelease(source)
            self._cf.CFRelease(tap)

    def _emit(self, trigger: object, name: str) -> None:
        """Several triggers, one dictation: releasing a mouse button must not end what the keys started."""
        if name == "down":
            self._down.add(trigger)
            if len(self._down) > 1:
                return
        elif name == "up":
            self._down.discard(trigger)
            if self._down:
                return
        elif name == "start":
            if self._owner is not None:
                return
            self._owner = trigger
        else:  # end, cancel
            if self._owner is not trigger:
                return
            self._owner = None
        self.on_event(name)

    def _lost(self, kind: str, code: int) -> bool:
        """Released without us seeing it. Believed only once macOS has reported this key as held: if it never
        does for some keyboard's Fn, a dictation must not be cut off."""
        held = self._key_held(code) if kind == "key" else self._button_held(code)
        if held:
            self._readable.add((kind, code))
            return False
        return (kind, code) in self._readable

    def _key_held(self, code: int) -> bool:
        return bool(self._cg.CGEventSourceKeyState(1, code))  # 1 = kCGEventSourceStateHIDSystemState: the real keyboard

    def _button_held(self, button: int) -> bool:
        return bool(self._cg.CGEventSourceButtonState(1, button))

    def _forget_stale_keys(self, det: HoldDetector) -> None:
        """Drop other keys whose release we never saw: macOS hides typing in password fields from every tap,
        and one key stuck "down" would stop the hold from ever arming again."""
        for code in det.down - det.keys:
            if not self._key_held(code):
                det.down.discard(code)

    def _release_missed(self, everything: bool = False) -> None:
        """Events were lost: release what is no longer held, so a dictation can't record on with nobody holding it."""
        now = time.monotonic()
        for det in self._detectors:
            for code in list(det.down):
                if everything or self._lost("key", code):
                    for name in det.key(code, 0, now):
                        self._emit(det, name)
        for button in list(self._mouse.held):
            if everything or self._lost("button", button):
                for name in self._mouse.event(OTHER_UP, button):
                    self._emit(self._mouse, name)

    def _pump(self) -> None:
        checked = time.monotonic()
        while not self._stop.is_set():
            delay = 5.0
            deadlines = [d for d in (det.deadline() for det in self._detectors) if d is not None]
            if deadlines:
                delay = max(0.01, min(deadlines) - time.monotonic())
            holding = bool(self._mouse.held) or any(det.down & det.keys for det in self._detectors)
            if holding:
                delay = min(delay, 0.5)  # look for a release that never arrived
            # True: return after each event. A key press sets a deadline, and it has to shorten this wait.
            self._cf.CFRunLoopRunInMode(self._mode, delay, True)
            now = time.monotonic()
            if now - checked >= 5:
                checked = now
                if not accessibility_trusted():  # switched off meanwhile: a tap left behind can stall the mouse
                    return
            if holding:
                self._release_missed()
            for det in self._detectors:
                for name in det.tick(now):
                    self._emit(det, name)

    def _on_tap(self, _proxy: int, kind: int, event: int, _refcon: int) -> int | None:
        try:
            if kind in TAP_DISABLED:
                for tap, _source in self._taps:  # the system turned a tap off (timeout); turn it back on
                    self._cg.CGEventTapEnable(tap, True)
                self._release_missed()
                return event
            button = button_index(kind, int(self._cg.CGEventGetIntegerValueField(event, MOUSE_BUTTON)) if kind in (OTHER_DOWN, OTHER_UP) else None)
            if button is not None:
                for name in self._mouse.event(kind, button):
                    self._emit(self._mouse, name)
                if self._mouse.swallows(kind, button):
                    return None
                return event
            code = keycode(int(self._cg.CGEventGetIntegerValueField(event, 9)))  # kCGKeyboardEventKeycode
            value = event_value(kind, code, int(self._cg.CGEventGetFlags(event)))
            if value is None:
                return event
            now = time.monotonic()
            for det in self._detectors:
                if value and code in det.keys:
                    self._forget_stale_keys(det)
                for name in det.key(code, value, now):
                    self._emit(det, name)
        except Exception:
            log.exception("hold-to-talk")
        return event


def start_mac_hotkey(
    on_event: Callable[[str], None], mouse_buttons: tuple[int, ...] = (3, 4), keys: tuple[str, ...] = ("fn", "right_control+right_option")
) -> HotkeySession:
    session = HotkeySession(on_event, mouse_buttons, keys)
    session.start()
    return session
