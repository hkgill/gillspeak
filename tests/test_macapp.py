"""gillspeak.app is assembled in ~/Applications and only re-signed when it changes."""

import json
import os
import plistlib
import signal
import subprocess
from types import SimpleNamespace

import pytest

from gillspeak import macapp, paths


def _setup(tmp_path, monkeypatch):
    binary = tmp_path / "gillspeak-menu"
    binary.write_bytes(b"menu v1")
    monkeypatch.setattr(macapp, "menu_binary", lambda: binary)
    monkeypatch.setattr(macapp, "app_path", lambda: tmp_path / "Applications" / "gillspeak.app")
    signed = []
    monkeypatch.setattr(macapp.subprocess, "run", lambda argv, **kw: signed.append(argv) if argv[0] == "codesign" else None)
    return binary, signed


def test_app_bundle_asks_for_the_microphone_in_its_own_name(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    app = macapp.build_app()
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert info["CFBundleIdentifier"] == macapp.APP_ID
    assert info["LSUIElement"] is True
    assert "NSMicrophoneUsageDescription" in info  # without it macOS kills gillspeakd when it opens the mic
    assert (app / "Contents" / "MacOS" / "gillspeak").read_bytes() == b"menu v1"


def test_app_is_signed_again_only_when_it_changes(tmp_path, monkeypatch):
    binary, signed = _setup(tmp_path, monkeypatch)
    macapp.build_app()
    macapp.build_app()
    assert len(signed) == 1 and signed[0][0] == "codesign"  # a new signature means asking for Accessibility again
    binary.write_bytes(b"menu v2")
    macapp.build_app()
    assert len(signed) == 2


def test_launch_info_passes_folders_but_never_secrets(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    app = macapp.build_app()
    info = json.loads((app / "Contents" / "Resources" / "launch.json").read_text())
    assert info["env.XDG_CONFIG_HOME"].endswith("config")
    assert "test-key" not in json.dumps(info)
    assert info["python"] and info["socket"].endswith("gillspeak.sock")


def test_a_failed_signature_leaves_the_old_app_in_place(tmp_path, monkeypatch):
    binary, _ = _setup(tmp_path, monkeypatch)
    app = macapp.build_app()
    binary.write_bytes(b"menu v2")

    def refuse(argv, **kw):
        raise subprocess.CalledProcessError(1, argv)

    monkeypatch.setattr(macapp.subprocess, "run", refuse)
    with pytest.raises(subprocess.CalledProcessError):
        macapp.build_app()
    assert (app / "Contents" / "MacOS" / "gillspeak").read_bytes() == b"menu v1"
    assert [p.name for p in app.parent.iterdir()] == ["gillspeak.app"]  # nothing half-built left behind


def test_changed_app_drops_the_permission_of_the_old_signature(tmp_path, monkeypatch):
    binary, _ = _setup(tmp_path, monkeypatch)
    ran = []
    monkeypatch.setattr(macapp.subprocess, "run", lambda argv, **kw: ran.append(argv[0]))
    macapp.build_app()
    assert ran == ["codesign"]  # a first install has no old permission
    binary.write_bytes(b"menu v2")
    macapp.build_app()
    assert ran == ["codesign", "codesign", "tccutil"]


def test_menu_is_compiled_again_only_when_its_source_changes(tmp_path, monkeypatch):
    src = tmp_path / "GillspeakMenu.swift"
    src.write_text("v1")
    monkeypatch.setattr(macapp, "menu_source", lambda: src)
    monkeypatch.setattr(macapp, "has_developer_tools", lambda: True)
    built = []

    def compile_(argv, **kw):
        built.append(argv)
        (paths.cache_dir() / "gillspeak-menu.new").write_bytes(b"binary")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(macapp.subprocess, "run", compile_)
    macapp.menu_binary()
    os.utime(src)
    macapp.menu_binary()
    assert len(built) == 1
    src.write_text("v2")
    os.utime(src, (0, 0))  # an installer may give a newer source an older date
    macapp.menu_binary()
    assert len(built) == 2


def test_no_developer_tools_says_how_to_get_them(monkeypatch):
    # /usr/bin/swiftc exists on every Mac, so its presence proves nothing
    monkeypatch.setattr(macapp, "has_developer_tools", lambda: False)
    with pytest.raises(SystemExit, match="xcode-select --install"):
        macapp.menu_binary()


def test_a_running_app_is_asked_to_quit_before_it_is_replaced(monkeypatch):
    running = [4242]
    killed = []

    def kill(pid, sig):
        killed.append((pid, sig))
        running.clear()

    monkeypatch.setattr(macapp, "_app_pids", lambda: list(running))
    monkeypatch.setattr(macapp, "_daemon_up", lambda sock: False)
    monkeypatch.setattr(macapp.os, "kill", kill)
    assert macapp.quit_running()
    assert killed == [(4242, signal.SIGTERM)]


def test_the_old_app_is_opened_again_if_the_new_one_cannot_be_signed(tmp_path, monkeypatch):
    app = tmp_path / "gillspeak.app"
    app.mkdir()
    opened = []

    def refuse():
        raise subprocess.CalledProcessError(1, ["codesign"])

    monkeypatch.setattr(macapp.sys, "platform", "darwin")
    monkeypatch.setattr(macapp, "menu_binary", lambda: None)
    monkeypatch.setattr(macapp, "quit_running", lambda: True)
    monkeypatch.setattr(macapp, "app_path", lambda: app)
    monkeypatch.setattr(macapp, "build_app", refuse)
    monkeypatch.setattr(macapp.subprocess, "run", lambda argv, **kw: opened.append(argv))
    with pytest.raises(SystemExit, match="codesign"):
        macapp.launch()
    assert opened == [["open", str(app)]]
