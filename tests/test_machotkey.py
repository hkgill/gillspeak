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
