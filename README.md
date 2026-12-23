<p align="center"><img src="docs/assets/icon.png" width="96" height="96" alt="gillspeak icon: a g whose middle is three lime sound bars"></p>

# gillspeak

[![CI](https://github.com/hkgill/gillspeak/actions/workflows/ci.yml/badge.svg)](https://github.com/hkgill/gillspeak/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Android 11+](https://img.shields.io/badge/android-11%2B-4A6600.svg)
![Local AI](https://img.shields.io/badge/AI-100%25%20on--device-4A6600.svg)
![Also on Linux](https://img.shields.io/badge/also-Fedora%20GNOME%20Wayland-294172.svg)

**AI models run locally on your Android phone. A free, open-source alternative to Wispr Flow for offline voice typing into any app and voice commands. No account needed. Also on Linux.**

**[📱 Download Android APK — v0.2.0 (experimental)](https://github.com/hkgill/gillspeak/releases/download/android-v0.2.0/gillspeak-0.2.0.apk)**

Android 11+ · arm64 phones · [Release notes](https://github.com/hkgill/gillspeak/releases/tag/android-v0.2.0) · [Install and setup](#-get-it-on-android)

Also available: [🐧 Linux desktop installation](#-linux-desktop).

The published Android 0.2.0 APK is local-only by default; its optional Gemini/Groq modes send audio if enabled. The feature descriptions below follow the current source on `main`, which has removed those cloud options.

> 🔒 **Nothing leaves your phone.** Speech recognition (Parakeet) and understanding (Gemma 4 E2B) run on the device. There's no account and no server, and it works with Wi-Fi off. The app has no cloud options at all: the network is used only to download the models once.

<p align="center"><img src="docs/assets/android-screens.png" width="880" alt="The gillspeak Android app's settings: the home screen with setup progress and one row per section, the speech and understanding page with Local only selected and Gemma downloading, and the bubble page in dark mode with a live preview of the round bubble"></p>

## ✨ Features

- 🫧 **A bubble over any keyboard**: keep the keyboard you like. A small round **g** floats over it whenever you type. Hold it and talk, let go, and clean text lands in the field. Or tap to start and tap again to finish.
- 🎙️ **Side-button commands**: make gillspeak your digital assistant, hold the side button and say "set a timer for 10 minutes", "text Sam I'm running late" or "add dentist tomorrow at 3 to my calendar". Texts and calls open Messages or Phone filled in; you tap Send. See [Voice commands](android/README.md#voice-commands).
- 🧠 **Local AI**: NVIDIA's Parakeet hears you, on the phone. Google's Gemma 4 E2B, also on the phone, understands commands the rules miss (about 0.4 s on a Galaxy S25), and anything it chose waits for your tap. See [Local AI](#-local-ai-what-runs-on-your-device).
- ✍️ **Clean text**: rules remove fillers and stutters, apply spoken commands ("new line", "question mark") and your dictionary. Gemma can also polish dictation, if you turn it on.
- 🌗 **Made for the phone**: light and dark themes, two panes on a foldable's inner screen, 48 dp touch targets and TalkBack labels.
- ⌨️ **Or a mic keyboard**: a full-screen gillspeak keyboard, for when you'd rather switch keyboards.
- 🐧 **Also on the Linux desktop**: hold Right Ctrl + Right Alt, speak, let go, and the text is pasted at your cursor. See [Linux desktop](#-linux-desktop).

<p align="center"><img src="docs/assets/bubble-states.png" width="720" alt="The bubble's states: the round g when ready; a night pill with a red dot, lime sound bars and a timer while listening; three lime dots while typing; amber 'Tap to retry' after a failure; and the wide bar, ready and listening"></p>

## 📱 Get it on Android

Download **[gillspeak-0.2.0.apk](https://github.com/hkgill/gillspeak/releases/download/android-v0.2.0/gillspeak-0.2.0.apk)** (experimental; Android 11+, arm64) on your phone and open it. See the [Android release notes](https://github.com/hkgill/gillspeak/releases/tag/android-v0.2.0) for installation details and the checksum. The app's **Setup** card walks you through the rest: the microphone, the floating bubble, the side button and (optionally) the keyboard and contacts. Then download Parakeet (640 MB, once, over Wi-Fi) and, if you want commands understood in your own words, Gemma (2.6 GB).

GitHub's **Latest** release currently points to the older Linux package because Android releases are marked as prereleases. Use the Android APK link above, or find the **Android** entries on the [Releases page](https://github.com/hkgill/gillspeak/releases).

Building it yourself, voice commands and how each piece works: [`android/README.md`](android/README.md). Plans, including stopping endless short-video scrolling: [ROADMAP.md](ROADMAP.md).

## 🧠 Local AI: what runs on your device

| Step | What runs | Where |
|---|---|---|
| Transcribe | NVIDIA **Parakeet-TDT 0.6B v3** (int8), through sherpa-onnx | Phone CPU (or desktop CPU) |
| Clean up | Rules: fillers, stutters, spoken commands, your dictionary | Phone (or desktop) |
| Understand | Rules first; **Gemma 4 E2B** through LiteRT-LM when they miss a command | Phone GPU |
| Act | A fixed list of commands, run through Android intents; texts and calls wait for your tap | Phone |

Each model is downloaded once and SHA256-checked; after that everything works offline. Why these models, and what we measured: [docs/android-on-device-ai.md](docs/android-on-device-ai.md).

## Supported platforms

| Platform | Status |
|---|---|
| **Android 11+** | ✅ The main app: floating bubble, keyboard and side-button commands. Tested on a Galaxy S25 and a Galaxy Z Fold5 |
| **Fedora Workstation, GNOME on Wayland** | ✅ Supported: one-script install, tested on real hardware and in CI |
| Other distros with GNOME on Wayland | ⚠️ Should work with the manual install; package names differ and shortcuts need adding by hand |
| KDE, Sway, Hyprland (Wayland) | ⚠️ Untested. Bind `gillspeak toggle` in your desktop's settings; hold-to-talk doesn't depend on the desktop |
| X11 sessions | ⚠️ Code path exists (`xclip`, `xdotool`) but is only tested with fakes |
| Debian / Ubuntu | ⚠️ Untested. May need `ydotool` 1.x; older 0.1.x releases use a different command syntax |
| **macOS** | ✅ Menu bar app: hold Fn (🌐), and the text is pasted. See [Mac](#-mac) |
| iOS, Windows | ❌ Not supported |

## 🍎 Mac

Hold **Fn (🌐)**, or **Right Control + Right Option**, or either side button on the mouse, speak, and let go. The text is pasted into whatever you were typing, and your previous clipboard comes back, images and files included. A pill at the bottom of the screen shows a scrolling waveform while you talk, then a traveling line while the text is written. Parakeet runs on the Mac. Nothing is uploaded unless you turn on the optional Gemini clean-up, and even then only the transcript text is sent.

Needs macOS 13 or later, Apple's command line tools (`xcode-select --install`) and [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/hkgill/gillspeak.git && cd gillspeak
uv tool install --python 3.12 .
gillspeak download-models     # once; about 490 MB, 640 MB on disk
gillspeak mac
```

If `gillspeak` is not found, run `uv tool update-shell` and open a new terminal. There is no ready-made download yet: each Mac builds its own copy, and copying gillspeak.app to another Mac does not work.

`gillspeak mac` builds **gillspeak.app** in `~/Applications` and opens it. The app lives in the menu bar and runs gillspeakd itself, so macOS asks for the microphone and Accessibility in gillspeak's name, not your terminal's. Allow both when asked; Accessibility is what lets it see the keys and press ⌘V. Choose **Open at Login** in the menu to start it with your Mac.

**Update:** `git pull && uv tool install --python 3.12 --reinstall . && gillspeak mac`. It restarts the app; if the app itself changed, macOS asks for Accessibility again.

**Uninstall:** turn off **Open at Login**, choose **Quit gillspeak**, then `rm -r ~/Applications/gillspeak.app && uv tool uninstall gillspeak`. Your config, history and models stay in `~/.config/gillspeak` and `~/.local/share/gillspeak`.

**Using Fn:** set System Settings → Keyboard → **Press 🌐 key to: Do Nothing**, or every dictation also opens the emoji picker or switches the input source. `gillspeak doctor` checks this. Fn held with another key (Fn + arrow is Page Up) is left alone.

Settings in `~/.config/gillspeak/config.toml`:

- `hotkey.mac_keys`: the keys to hold. Default `["fn", "right_control+right_option"]`. Names: `fn`, `left_`/`right_` + `control`, `option`, `command`, `shift`. Most Apple keyboards have no Right Control, so use Fn or, for example, `"right_command+right_option"`.
- `hotkey.mouse_buttons`: mouse buttons to hold (3 and 4, the usual back and forward buttons). That click is not also sent to the app underneath. `[]` leaves the mouse alone.
- `inject.paste_chord = "ctrl+v"` is sent as ⌘V, using the key that types V in your keyboard layout (Dvorak included).

When your clipboard is put back after pasting, the dictated text is marked so clipboard managers such as Maccy or Raycast don't record it. If the clipboard was empty, or `inject.restore_clipboard` is off, the text stays on it as an ordinary copy. Music and Spotify pause while you talk. The same dictionary, rules, snippets and history as the Linux app apply. The log is in `~/Library/Logs/gillspeak/gillspeakd.log` (menu → **Show log**).

## 🐧 Linux desktop

The desktop app does the same thing at your cursor: hold Right Ctrl + Right Alt (or tap Ctrl+Space), speak, and clean text is pasted. It runs Parakeet on your CPU, with Silero VAD to trim silence. Optional cloud clean-up with Gemini is off unless you turn it on, and even then only transcript *text* is sent, never audio.

<p align="center"><img src="docs/assets/local-flow.png" width="820" alt="You talk, the local AI speech model transcribes it, rules clean it up, and the text lands at your cursor, all inside your phone or computer. No account, no network, nothing leaves your device."></p>

Needs Python 3.12+, a microphone, and about 1 GB of RAM for the speech model. Reports from other setups are welcome: open an issue with your `gillspeak doctor` output.

### Install

```bash
git clone https://github.com/hkgill/gillspeak.git && cd gillspeak
scripts/setup-fedora.sh
```

The script:

1. installs `wl-clipboard ydotool libnotify pipewire-utils portaudio-devel uv`;
2. sets up `ydotoold` with a socket your user owns (`/run/ydotoold/socket`) and tests it;
3. installs gillspeak with `uv tool install` (puts `gillspeak` and `gillspeakd` in `~/.local/bin`);
4. downloads the Parakeet and Silero VAD models (SHA256-checked);
5. installs `gillspeak-keyd`, the hold-to-talk helper (root service; see below);
6. installs and starts the `gillspeakd` systemd user service;
7. adds GNOME shortcuts, warning you if something already uses Ctrl+Space (IBus often does);
8. offers the optional Gemini clean-up (off unless you say yes) and runs `gillspeak doctor`.

Upgrading from Murmur (the old name)? Run the script again: it removes the old service, command and shortcuts, and gillspeak moves your config, dictionary, history, models and stored key over on first run.

Manual install: `uv tool install --python 3.12 .`, then `gillspeak download-models`, copy `systemd/gillspeakd.service` to `~/.config/systemd/user/` and `systemctl --user enable --now gillspeakd`. For hold-to-talk, run `scripts/install-keyd.sh`.

**Update:** `git pull && scripts/setup-fedora.sh --no-models`. `gillspeak doctor` warns if the hold-to-talk helper is older than your install.

**Uninstall:** `scripts/uninstall.sh` removes the services, shortcuts and command but keeps your config, history and models; add `--purge` to remove those and the stored API key too.

#### Optional: cloud clean-up with Gemini

gillspeak works fully offline and needs no key. If you want AI polish on longer or corrected dictations (self-corrections, "$4,250", grammar), you can opt in to Gemini Flash-Lite: gillspeak then sends the transcript **text** (never audio) of those dictations to Google. Set `provider = "gemini"` under `[llm]` in `~/.config/gillspeak/config.toml` (the setup script can do it for you) and store a key. The free tier works.

1. Sign in at [Google AI Studio](https://aistudio.google.com/apikey) with a Google account and click **Create API key**. No credit card is needed for the free tier.
2. Store it and tell the daemon:

   ```bash
   gillspeak set-key        # paste the key, then Enter; stored in the GNOME keyring (libsecret)
   gillspeak reload
   gillspeak doctor         # checks the key and lists the Flash-Lite model IDs your key can use
   ```

   If no keyring is available, the key goes to `~/.config/gillspeak/env` (mode 0600). gillspeakd reads it on every `gillspeak reload`, so a rotated key takes effect without a restart.
3. The default model is `gemini-3.5-flash-lite` (56/58 = 96.6% on the eval set with the `clean_v2` prompt, ~1 s median). If `gillspeak doctor` says your key can't use it, pick another ID from its list and set `model` under `[llm]` in `~/.config/gillspeak/config.toml`. Prefer versioned IDs: aliases such as `gemini-flash-lite-latest` can change underneath you.

**Is the free tier enough?** Usually. Google shows your project's exact limits in AI Studio (Projects → rate limits); for Flash-Lite they have been around 30 requests a minute and a few hundred a day. gillspeak uses far less than you'd expect:

- short, clean dictations (under 12 words, no "sorry"/"I mean", no lists) never call Gemini;
- one dictation is one request, with no retries;
- if you hit a limit (HTTP 429), gillspeak pastes the rules-cleaned text, pauses Gemini for 60 s, and shows a notification. Nothing is lost.

`gillspeak stats` shows how many dictations used the LLM. `gillspeak eval --provider gemini` scores the clean-up on the bundled eval set; it sends one request per test case, spaced 4 s apart (`--delay`), and stops after a second 429; use `--limit 10` to spend fewer requests.

**Privacy on the free tier.** Google may use free-tier prompts and responses to improve its products, and humans may review them. Your audio never leaves the laptop, but the transcript text does, and dictations often include private messages. For daily use with private messages, enable billing on the project (Flash-Lite costs a fraction of a cent per dictation), or keep the default `llm.provider = "none"`, where nothing leaves your computer. Either way, use a **dedicated** key restricted to the Generative Language API, and set a budget alert if billing is on.

### Use

| Shortcut | Command | What it does |
|---|---|---|
| Hold Right Ctrl + Right Alt | | Hold to talk; release to paste (needs `gillspeak-keyd`, below) |
| Ctrl+Space | `gillspeak toggle` | Start/stop dictation |
| Ctrl+Alt+Space | `gillspeak toggle --raw` | Dictate without the LLM |
| Ctrl+Shift+Space | `gillspeak toggle --mode formal` | Dictate in a formal tone |
| Ctrl+Alt+Esc | `gillspeak cancel` | Discard the current recording |
| | `gillspeak paste-last` | Paste the last result again |
| | `gillspeak history [-n 20] [--diff]` | Raw vs cleaned text |
| | `gillspeak stats [--days 30]` | Words, LLM %, p50/p90 latency, cost |
| | `gillspeak status` / `gillspeak reload` | Daemon state / reload config and dictionary |
| | `gillspeak doctor` | Check the setup, with a fix hint for each problem |
| | `gillspeak bench clip.wav …` | ASR load time, RTF, latency, RSS (and WER if `clip.txt` exists) |
| | `gillspeak eval [--limit N] [--delay 4]` | Run the bundled LLM evaluation set (target ≥ 95%); requests are spaced out and a 429 waits once, then stops |

Spoken commands: "new line", "new paragraph", "bullet point", "question mark", and "full stop"/"period" at the end of an utterance. Turn any of them off with `rules.disabled_commands`.

**Hold-to-talk** comes from `gillspeak-keyd`, a small root service (`scripts/install-keyd.sh`, also run by the setup script). GNOME shortcuts can't bind modifier keys on their own, so it reads the keyboards directly, and it is the only process that does. It sends gillspeakd only events about that chord, over a socket only you can open: start (both keys held alone for 0.3 s), end (released), cancel (a third key joined, as in Ctrl+Alt+T, so the recording is discarded), and down/up (the chord is physically held/released: a paste waits for "up", so it never lands as Ctrl+Alt+V). No other key is ever reported. A quick tap does nothing. Root runs a root-owned copy in `/usr/local/libexec`, not your tool install. Turn it off with `hotkey.hold_to_talk = false` and `gillspeak reload`; remove it with `scripts/install-keyd.sh --uninstall`.

**Terminals** paste with Ctrl+Shift+V. Either add Ctrl+V as a paste shortcut in Ptyxis/GNOME Terminal (recommended), or bind another shortcut to `gillspeak toggle --chord ctrl+shift+v`.

### Configure

- `~/.config/gillspeak/config.toml`: every option, with comments. It is created on first run; see `DEFAULT_CONFIG_TOML` in `gillspeak/config.py`.
- `~/.config/gillspeak/dictionary.toml`: spoken → written replacements, and `bias` terms that go to ASR hotwords and to the LLM as preferred spellings:

```toml
[replace]
"super base" = "Supabase"
"cube control" = "kubectl"

[bias]
terms = ["Supabase", "Fedora", "Parakeet"]
```

Changes to `[audio]`, `[asr]` or the bias terms need `systemctl --user restart gillspeakd`. Everything else applies after `gillspeak reload`.

### How it works

```
gillspeak toggle ──JSON over $XDG_RUNTIME_DIR/gillspeak.sock──► gillspeakd
  Recorder (300 ms pre-roll) → Silero VAD trim → Parakeet (warm) → rules
  → [optional, off by default: gate → Gemini Flash-Lite (2.5 s budget) → validator]
  → wl-copy + ydotool Ctrl+V → SQLite history
```

Everything on the default path runs on your computer. The bracketed step only runs if you set `llm.provider = "gemini"`.

- **CLI** (`gillspeak/cli.py`) imports only the standard library, so a hotkey reaches the daemon in well under 100 ms.
- **Rules** (`rules.py`) remove fillers and stutters, apply spoken commands and the dictionary, and fix spacing.
- **Gate** (`gate.py`), when cloud clean-up is on, calls the LLM only for ≥ 12 words, corrections ("sorry", "I mean", "scratch that"…), lists, non-default modes, or `llm.always`.
- **Validator** (`validate.py`) rejects empty output, output that is too short or too long, preambles ("Sure, here's…"), and output where a number from the input has gone missing.
- **Injector** (`inject.py`) passes text to `wl-copy` through stdin (never argv), sends the paste chord with ydotool keycodes, then puts your previous clipboard back, unless you copied something else in the meantime. If ydotool is down, the text stays on the clipboard and a notification tells you to press Ctrl+V.
- **History** (`~/.local/share/gillspeak/history.db`) keeps text for `history.keep_days` (0 = metrics only). Audio is never written to disk unless `debug.save_audio = true`.

### ⌚ Agent watch face (preview)

A Wear OS watch face for a Galaxy Watch that shows what Claude Code and Codex are doing on this computer: an arc per agent filling up through its plan, and an amber ring when one needs your answer. Hooks record each agent's progress, `gillspeak agents serve` shares a summary on your local network (with a token), and a small watch app hands it to the face. It hasn't been tried on a watch yet. Setup and what it shares: [docs/agent-watch-face.md](docs/agent-watch-face.md).

## Develop

Android: see [Build and install](android/README.md#build-and-install). Desktop:

```bash
uv venv -p 3.12 && uv pip install -e '.[dev]'
.venv/bin/pytest
```

The tests mock the audio stream, subprocesses and HTTP, so they need neither models nor a desktop session. `GILLSPEAK_TEST_MODELS=~/.local/share/gillspeak/models pytest tests/test_models_integration.py` also runs the real Silero and Parakeet models.

`gillspeak/prompts/clean_v2.txt` holds the system prompt. If you change it, add `clean_v3.txt`, bump `PROMPT_VERSION` in `cleaner.py` (history records which version was used), and re-run `gillspeak eval`.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, the test rules (every bug fix needs a regression test) and prompt changes, and [SECURITY.md](SECURITY.md) to report vulnerabilities privately. Changes are listed in [CHANGELOG.md](CHANGELOG.md). Everyone is expected to follow the [code of conduct](CODE_OF_CONDUCT.md).

## License

[MIT](LICENSE)
