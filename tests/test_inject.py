import asyncio

import pytest

from gillspeak import inject
from gillspeak.config import InjectConfig
from gillspeak.inject import CHORD_KEYS, InjectError, MacInjector, WaylandInjector, X11Injector, is_typeable


class FakeRun:
    def __init__(self, clipboard=None, ydotool_rc=0, ydotool_err=b""):
        self.calls = []
        self.clipboard = clipboard
        self.ydotool_rc = ydotool_rc
        self.ydotool_err = ydotool_err

    async def __call__(self, argv, stdin=None, *, capture=True, timeout=3.0, env=None):
        self.calls.append({"argv": argv, "stdin": stdin, "capture": capture, "env": env})
        tool = argv[0]
        if tool == "wl-paste":
            if "--list-types" in argv:
                return (0, b"text/plain;charset=utf-8\nUTF8_STRING\n", b"") if self.clipboard is not None else (1, b"", b"")
            return 0, (self.clipboard or "").encode(), b""
        if tool == "wl-copy":
            self.clipboard = stdin.decode()
            return 0, b"", b""
        if tool == "ydotool":
            return self.ydotool_rc, b"", self.ydotool_err
        return 0, b"", b""

    def argvs(self, tool):
        return [c for c in self.calls if c["argv"][0] == tool]


@pytest.fixture
def ysock(tmp_path, monkeypatch):
    sock = tmp_path / "ydotool.sock"
    sock.touch()
    monkeypatch.setenv("YDOTOOL_SOCKET", str(sock))
    return sock


def cfg(**kw):
    base = dict(settle_ms=0, restore_delay_ms=0)
    base.update(kw)
    return InjectConfig(**base)


async def test_paste_goes_via_stdin_and_sends_ctrl_v(monkeypatch, ysock):
    fake = FakeRun(clipboard=None)
    monkeypatch.setattr(inject, "run", fake)
    await WaylandInjector(cfg()).insert("Hello — world")
    copy = fake.argvs("wl-copy")[0]
    assert copy["stdin"] == "Hello — world".encode()
    assert "Hello — world" not in " ".join(copy["argv"])
    assert copy["capture"] is False  # wl-copy forks; we must not wait on its pipes
    ydo = fake.argvs("ydotool")[0]
    assert ydo["argv"] == ["ydotool", "key", "29:1", "47:1", "47:0", "29:0"]
    assert ydo["env"]["YDOTOOL_SOCKET"] == str(ysock)


async def test_ctrl_shift_v_chord(monkeypatch, ysock):
    fake = FakeRun()
    monkeypatch.setattr(inject, "run", fake)
    await WaylandInjector(cfg()).insert("x", chord="ctrl+shift+v")
    assert fake.argvs("ydotool")[0]["argv"][2:] == ["29:1", "42:1", "47:1", "47:0", "42:0", "29:0"]
    assert CHORD_KEYS["ctrl+shift+v"] == ["29:1", "42:1", "47:1", "47:0", "42:0", "29:0"]


async def test_clipboard_restored(monkeypatch, ysock):
    fake = FakeRun(clipboard="previous")
    monkeypatch.setattr(inject, "run", fake)
    inj = WaylandInjector(cfg())
    await inj.insert("dictated")
    await inj._restore_task
    assert fake.clipboard == "previous"


async def test_clipboard_not_restored_if_user_copied_meanwhile(monkeypatch, ysock):
    fake = FakeRun(clipboard="previous")
    monkeypatch.setattr(inject, "run", fake)
    inj = WaylandInjector(cfg(restore_delay_ms=50))
    await inj.insert("dictated")
    fake.clipboard = "user copied this"
    await inj._restore_task
    assert fake.clipboard == "user copied this"


async def test_restore_disabled(monkeypatch, ysock):
    fake = FakeRun(clipboard="previous")
    monkeypatch.setattr(inject, "run", fake)
    await WaylandInjector(cfg(restore_clipboard=False)).insert("dictated")
    assert fake.clipboard == "dictated"
    assert not fake.argvs("wl-paste")


async def test_missing_ydotool_socket_leaves_text_on_clipboard(monkeypatch, tmp_path):
    monkeypatch.setenv("YDOTOOL_SOCKET", str(tmp_path / "nope"))
    fake = FakeRun()
    monkeypatch.setattr(inject, "run", fake)
    with pytest.raises(InjectError) as e:
        await WaylandInjector(cfg()).insert("keep me")
    assert e.value.copied is True
    assert fake.clipboard == "keep me"


async def test_ydotool_failure_detected(monkeypatch, ysock):
    fake = FakeRun(ydotool_err=b"failed to connect socket `/tmp/.ydotool_socket': Connection refused")
    monkeypatch.setattr(inject, "run", fake)
    with pytest.raises(InjectError) as e:
        await WaylandInjector(cfg()).insert("x")
    assert e.value.copied and e.value.kind == "ydotool"


async def test_type_method_short_ascii(monkeypatch, ysock):
    fake = FakeRun()
    monkeypatch.setattr(inject, "run", fake)
    await WaylandInjector(cfg(method="type")).insert("hello world")
    ydo = fake.argvs("ydotool")[0]
    assert ydo["argv"] == ["ydotool", "type", "--key-delay", "2", "--file", "-"]
    assert ydo["stdin"] == b"hello world"
    assert not fake.argvs("wl-copy")


async def test_type_method_falls_back_to_paste_for_unicode(monkeypatch, ysock):
    fake = FakeRun()
    monkeypatch.setattr(inject, "run", fake)
    await WaylandInjector(cfg(method="type")).insert("café")
    assert fake.argvs("wl-copy")


def test_is_typeable():
    assert is_typeable("plain ascii")
    assert not is_typeable("naïve")
    assert not is_typeable("two\nlines")
    assert not is_typeable("x" * 300)


async def test_x11(monkeypatch):
    fake = FakeRun()
    monkeypatch.setattr(inject, "run", fake)
    await X11Injector(cfg(restore_clipboard=False)).insert("hi")
    argvs = [c["argv"] for c in fake.calls]
    assert argvs[0] == ["xclip", "-selection", "clipboard", "-i"]
    assert fake.calls[0]["stdin"] == b"hi"
    assert argvs[1] == ["xdotool", "key", "--clearmodifiers", "ctrl+v"]


async def test_real_run_does_not_hang_on_forking_child():
    # A child that forks and keeps stdout open must not block run(capture=False).
    code, _, _ = await asyncio.wait_for(
        inject.run(["sh", "-c", "sleep 5 & exit 0"], stdin=b"", capture=False), timeout=2.0
    )
    assert code == 0


def test_session_type(monkeypatch):
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    assert inject.session_type() == "x11"
    assert isinstance(inject.make_injector(InjectConfig()), X11Injector)
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    assert isinstance(inject.make_injector(InjectConfig()), WaylandInjector)
    monkeypatch.delenv("XDG_SESSION_TYPE", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(inject.sys, "platform", "darwin")
    assert inject.session_type() == "macos"
    assert isinstance(inject.make_injector(InjectConfig()), MacInjector)


class MacPaste:
    def __init__(self, clipboard=None):
        self.clipboard = clipboard
        self.posted = []

    async def __call__(self, argv, stdin=None, *, capture=True, timeout=3.0, env=None):
        if argv[0] == "pbpaste":
            if self.clipboard is None:
                return 1, b"", b""
            return 0, self.clipboard.encode(), b""
        if argv[0] == "pbcopy":
            assert env is not None and env["LANG"].endswith("UTF-8")  # else pbcopy garbles é and emoji
            self.clipboard = stdin.decode()
            return 0, b"", b""
        return 0, b"", b""


async def test_mac_paste_uses_pbcopy_and_command_v(monkeypatch):
    fake = MacPaste(clipboard="previous")
    monkeypatch.setattr(inject, "run", fake)
    posted = []
    # Dvorak: V is where QWERTY has the period key (0x2F)
    inj = MacInjector(cfg(), poster=lambda keys, code: posted.append((keys, code)), find_keycode=lambda: 0x2F)
    await inj.insert("Hello")
    await inj._restore_task
    assert posted == [(("command", "v"), 0x2F)]
    assert fake.clipboard == "previous"


async def test_mac_does_not_overwrite_an_image_on_the_clipboard_with_nothing(monkeypatch):
    fake = MacPaste(clipboard="")  # pbpaste prints nothing when an image or file is copied
    monkeypatch.setattr(inject, "run", fake)
    inj = MacInjector(cfg(), poster=lambda keys, code: None)
    await inj.insert("Hello")
    assert inj._restore_task is None
    assert fake.clipboard == "Hello"


class MacHelper(MacPaste):
    """gillspeak.app's clip-save / clip-set / clip-restore, on top of pbpaste."""

    def __init__(self, items):
        super().__init__()
        self.items = items  # what clip-save prints: opaque bytes standing for every type on the clipboard
        self.transient = False

    async def __call__(self, argv, stdin=None, *, capture=True, timeout=3.0, env=None):
        if argv[0] != "/app/helper":
            if argv[0] == "pbpaste":
                return (0, self.clipboard.encode(), b"") if self.clipboard else (0, b"", b"")
            return await super().__call__(argv, stdin, capture=capture, timeout=timeout, env=env)
        if argv[1] == "clip-save":
            return (0, self.items, b"") if self.items else (3, b"", b"")
        if argv[1] == "clip-set":
            self.clipboard, self.items, self.transient = stdin.decode(), b"text:" + stdin, "--transient" in argv
            return 0, b"", b""
        if argv[1] == "clip-restore":
            self.items, self.clipboard = stdin, None
            return 0, b"", b""
        raise AssertionError(argv)


async def test_mac_puts_back_an_image_after_pasting(monkeypatch):
    fake = MacHelper(items=b"<png and file url>")
    monkeypatch.setattr(inject, "run", fake)
    inj = MacInjector(cfg(), poster=lambda keys, code: None, helper=lambda: "/app/helper")
    await inj.insert("Hello")
    assert fake.clipboard == "Hello" and fake.transient  # clipboard managers skip it
    await inj._restore_task
    assert fake.items == b"<png and file url>"


async def test_mac_still_pastes_and_restores_the_text_when_the_clipboard_cannot_be_saved(monkeypatch):
    fake = MacHelper(items=b"")
    fake.clipboard = "previous"

    async def runner(argv, *args, **kwargs):
        if argv[1:2] == ["clip-save"]:
            raise TimeoutError
        return await fake(argv, *args, **kwargs)

    monkeypatch.setattr(inject, "run", runner)
    inj = MacInjector(cfg(), poster=lambda keys, code: None, helper=lambda: "/app/helper")
    await inj.insert("Hello")
    await inj._restore_task
    assert fake.clipboard == "previous"


async def test_mac_keeps_the_text_if_the_clipboard_was_empty(monkeypatch):
    fake = MacHelper(items=b"")
    monkeypatch.setattr(inject, "run", fake)
    inj = MacInjector(cfg(), poster=lambda keys, code: None, helper=lambda: "/app/helper")
    await inj.insert("Hello")
    assert inj._restore_task is None
    assert fake.clipboard == "Hello" and not fake.transient  # it stays, so clipboard history may keep it


async def test_mac_paste_failure_leaves_the_text_copied(monkeypatch):
    fake = MacPaste()
    monkeypatch.setattr(inject, "run", fake)

    def boom(_keys, _code):
        raise OSError("not trusted")

    with pytest.raises(InjectError) as e:
        await MacInjector(cfg(), poster=boom).insert("keep me")
    assert e.value.copied is True and e.value.kind == "paste"
    assert fake.clipboard == "keep me"


def test_ydotool_socket_discovery(monkeypatch, tmp_path):
    monkeypatch.delenv("YDOTOOL_SOCKET", raising=False)
    monkeypatch.setattr(inject, "SETUP_SOCKET", tmp_path / "missing")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert str(inject.ydotool_socket()) == "/tmp/.ydotool_socket"
    (tmp_path / ".ydotool_socket").touch()
    assert inject.ydotool_socket() == tmp_path / ".ydotool_socket"
    setup = tmp_path / "setup.sock"
    setup.touch()
    monkeypatch.setattr(inject, "SETUP_SOCKET", setup)
    assert inject.ydotool_socket() == setup
    monkeypatch.setenv("YDOTOOL_SOCKET", "/custom")
    assert str(inject.ydotool_socket()) == "/custom"
