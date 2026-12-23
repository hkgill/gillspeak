"""Right Control + Right Option becomes the same hold events as gillspeak-keyd."""

from gillspeak.keyd import HoldDetector
from gillspeak.machotkey import (
    FLAGS_CHANGED,
    KEY_DOWN,
    OTHER_DOWN,
    OTHER_UP,
    RIGHT_CONTROL,
    RIGHT_OPTION,
    MouseTrigger,
    event_value,
    mouse_mask,
)


def feed(detector, kind, keycode, flags, now):
    value = event_value(kind, keycode, flags)
    assert value is not None
    return detector.key(keycode, value, now)


def test_right_control_and_option_arm_then_start_and_end():
    detector = HoldDetector(keys=(RIGHT_CONTROL, RIGHT_OPTION), hold_s=0.3)
    # Device masks: right control 0x2000, right option 0x40, both set once the second key is down.
    assert feed(detector, FLAGS_CHANGED, RIGHT_CONTROL, 0x2000, 0.0) == []
    assert feed(detector, FLAGS_CHANGED, RIGHT_OPTION, 0x2000 | 0x40, 0.0) == ["down"]
    assert detector.tick(0.29) == []
    assert detector.tick(0.30) == ["start"]
    assert feed(detector, FLAGS_CHANGED, RIGHT_OPTION, 0x2000, 1.0) == []
    assert feed(detector, FLAGS_CHANGED, RIGHT_CONTROL, 0, 1.0) == ["end", "up"]


def test_another_key_cancels_an_active_hold():
    detector = HoldDetector(keys=(RIGHT_CONTROL, RIGHT_OPTION), hold_s=0.3)
    feed(detector, FLAGS_CHANGED, RIGHT_CONTROL, 0x2000, 0.0)
    feed(detector, FLAGS_CHANGED, RIGHT_OPTION, 0x2000 | 0x40, 0.0)
    assert detector.tick(0.3) == ["start"]
    assert feed(detector, KEY_DOWN, 0x00, 0, 0.4) == ["cancel"]
    assert event_value(FLAGS_CHANGED, 0x99, 0) is None


def test_modifier_release_is_a_key_up():
    assert event_value(FLAGS_CHANGED, RIGHT_CONTROL, 0) == 0
    assert event_value(FLAGS_CHANGED, RIGHT_OPTION, 0x40) == 1


def test_either_side_button_holds_to_talk_and_is_swallowed():
    mouse = MouseTrigger((3, 4))
    assert mouse.event(OTHER_DOWN, 3) == ["down", "start"]
    assert mouse.swallows(OTHER_DOWN, 3)
    assert mouse.event(OTHER_DOWN, 4) == []  # already holding
    assert mouse.event(OTHER_UP, 3) == []  # the other side button is still down
    assert mouse.event(OTHER_UP, 4) == ["end", "up"]
    assert not mouse.swallows(OTHER_DOWN, 0)
    assert mouse.event(KEY_DOWN, 3) == []


def test_tap_only_sees_the_mouse_events_the_buttons_need():
    from gillspeak.machotkey import LEFT_DOWN, RIGHT_DOWN

    side = mouse_mask((3, 4))
    assert side & (1 << OTHER_DOWN) and side & (1 << OTHER_UP)
    assert not side & (1 << LEFT_DOWN)  # ordinary clicks never wait on Python
    assert not side & (1 << RIGHT_DOWN)
    assert mouse_mask((1,)) & (1 << RIGHT_DOWN)
    assert mouse_mask(()) == 0


def test_fn_alone_holds_to_talk_and_the_globe_code_is_the_same_key():
    from gillspeak.machotkey import FN, GLOBE, keycode, parse_keys

    detector = HoldDetector(keys=parse_keys("fn"), hold_s=0.3)
    assert keycode(GLOBE) == FN
    assert feed(detector, FLAGS_CHANGED, FN, 0x800000, 0.0) == ["down"]
    assert detector.tick(0.3) == ["start"]
    assert feed(detector, FLAGS_CHANGED, FN, 0, 1.0) == ["end", "up"]


def test_fn_with_another_key_is_left_alone():
    from gillspeak.machotkey import FN, parse_keys

    detector = HoldDetector(keys=parse_keys("fn"), hold_s=0.3)
    feed(detector, FLAGS_CHANGED, FN, 0x800000, 0.0)
    assert feed(detector, KEY_DOWN, 0x7E, 0x800000, 0.1) == []  # Fn + Up is Page Up, not dictation
    assert detector.tick(0.5) == []


def test_key_names_match_the_config():
    from gillspeak.config import MAC_KEY_NAMES
    from gillspeak.machotkey import KEY_NAMES, RIGHT_CONTROL, RIGHT_OPTION, parse_keys

    assert set(KEY_NAMES) == MAC_KEY_NAMES
    assert parse_keys("right_control+right_option") == (RIGHT_CONTROL, RIGHT_OPTION)


class _FakeInput:
    """The two CoreGraphics questions "is this key / button physically held?"."""

    def __init__(self, held=()):
        self.held = set(held)

    def CGEventSourceKeyState(self, _state, code):
        return code in self.held

    def CGEventSourceButtonState(self, _state, button):
        return ("mouse", button) in self.held


def _session(held=()):
    from gillspeak.machotkey import HotkeySession

    events = []
    session = HotkeySession(events.append)
    session._cg = _FakeInput(held)
    return session, events


def _hold_fn(session):
    from gillspeak.machotkey import FN

    det = session._detectors[0]
    for name in det.key(FN, 1, 0.0) + det.tick(0.3):
        session._emit(det, name)


def test_a_key_released_inside_a_password_field_does_not_block_dictation():
    from gillspeak.machotkey import FN

    session, _ = _session()
    det = session._detectors[0]
    det.key(0x00, 1, 0.0)  # "a" pressed; macOS hid its release
    session._forget_stale_keys(det)
    det.key(FN, 1, 1.0)
    assert det.tick(1.3) == ["start"]


def test_a_key_still_held_does_block_dictation():
    from gillspeak.machotkey import FN

    session, _ = _session(held=[0x00])
    det = session._detectors[0]
    det.key(0x00, 1, 0.0)
    session._forget_stale_keys(det)
    det.key(FN, 1, 1.0)
    assert det.tick(1.3) == []


def test_lost_releases_end_the_dictation():
    from gillspeak.machotkey import FN

    session, events = _session(held=[FN])
    _hold_fn(session)
    session._release_missed()
    assert events == ["down", "start"]  # still held: carry on
    session._cg.held.clear()
    session._release_missed()
    assert events == ["down", "start", "end", "up"]


def test_a_key_macos_never_reports_as_held_is_not_cut_off():
    session, events = _session(held=[])
    _hold_fn(session)
    session._release_missed()
    assert events == ["down", "start"]


def test_releasing_a_side_button_does_not_end_what_the_keys_started():
    session, events = _session()
    _hold_fn(session)
    for kind in (OTHER_DOWN, OTHER_UP):
        for name in session._mouse.event(kind, 3):
            session._emit(session._mouse, name)
    assert events == ["down", "start"]
    det = session._detectors[0]
    from gillspeak.machotkey import FN

    for name in det.key(FN, 0, 2.0):
        session._emit(det, name)
    assert events == ["down", "start", "end", "up"]


def test_each_event_wakes_the_listener(monkeypatch):
    """A press sets the hold deadline. If the run loop kept waiting, dictation would start seconds late."""
    from gillspeak.machotkey import HotkeySession

    session = HotkeySession(lambda name: None)
    calls = []

    class RunLoop:
        def CFRunLoopRunInMode(self, _mode, delay, return_after_event):
            calls.append((delay, return_after_event))
            session._stop.set()

    session._cf, session._mode = RunLoop(), None
    session._pump()
    assert calls == [(5.0, True)]
