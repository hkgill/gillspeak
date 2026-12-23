import shutil
import sys
import tempfile

import pytest

_short_tmp: str | None = None


def pytest_configure(config):
    """macOS keeps temp dirs under /var/folders/…, too long for a Unix socket path (104 bytes)."""
    global _short_tmp
    if sys.platform == "darwin" and not config.option.basetemp:
        _short_tmp = tempfile.mkdtemp(prefix="gs-", dir="/tmp")
        config.option.basetemp = _short_tmp


def pytest_unconfigure(config):
    if _short_tmp is not None:
        shutil.rmtree(_short_tmp, ignore_errors=True)


class _StoppedHotkey:
    def stop(self) -> None:
        return None


@pytest.fixture(autouse=True)
def no_mac_hotkey(monkeypatch):
    """Reload tests must not open a real Accessibility event tap."""
    monkeypatch.setattr("gillspeak.machotkey.start_mac_hotkey", lambda *args, **kwargs: _StoppedHotkey())


@pytest.fixture(autouse=True)
def isolated_xdg(tmp_path, monkeypatch):
    """Never touch the real ~/.config, ~/.local/share or the real daemon socket."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("GILLSPEAK_SOCKET", str(tmp_path / "gillspeak.sock"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GILLSPEAK_HELPER", raising=False)  # set when gillspeak.app started this shell's daemon
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)  # the injector would ask the real compositor
