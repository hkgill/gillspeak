# Changelog

All notable changes to gillspeak (called Murmur up to 0.5.1). The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- **Android downloads first.** The repository README now links directly to the public Android 0.2.0 APK, with Linux installation secondary. Both install guides identify the experimental Android release, explain GitHub's Linux-only "Latest" link, and distinguish the published APK from current source features.
- **Android: a new look, from a Claude Design canvas.** Settings is now a home screen that shows what still needs setting up, then one row per section that opens its own page; foldables show two panes. The bubble is a round night-black **g** with three lime sound bars, the side-button wave and cards are lime, and the launcher icon matches. Figtree is bundled (SIL Open Font License).
- **Murmur is now gillspeak, everywhere.** The commands are `gillspeak`, `gillspeakd` and `gillspeak-keyd`, the services `gillspeakd.service` and `gillspeak-keyd.service`, and the folders `~/.config/gillspeak`, `~/.local/share/gillspeak` and `~/.cache/gillspeak`. **Upgrading keeps everything:** on first run gillspeak moves the old `murmur` folders over (config, dictionary, history, models) and copies the API key from the old keyring entry. Re-run `scripts/setup-fedora.sh`: it removes the old service, command, shortcuts, ydotool drop-in and hold-to-talk helper (`scripts/remove-legacy-murmur.sh`) before installing the new ones. The Android app's package id is now `dev.hkgill.gillspeak`, so it installs as a new app.

- **Local only by default: nothing leaves your computer or phone.** Desktop: `llm.provider` now defaults to `"none"` (speech recognition and rule clean-up are local; Gemini clean-up is opt-in, sends transcript text only, and the setup script asks before enabling it). `gillspeak eval --provider gemini` scores Gemini without turning it on. Android: the Local engine is the default and listed first; Gemini and Groq are labelled as optional cloud engines that send audio. Existing configs keep the provider they set.

### Added
- **Mac menu bar app.** `gillspeak mac` builds and opens gillspeak.app, which runs the same local dictation on macOS: hold Fn (🌐), Right Control and Right Option, or either mouse side button, and the text is pasted with ⌘V. The keys are `hotkey.mac_keys`. The app runs gillspeakd, so macOS asks for the microphone and Accessibility in gillspeak's name, and **Open at Login** starts it with the Mac. Your clipboard comes back after pasting, images and files included, and dictated text that is replaced that way is marked so clipboard managers skip it. ⌘V follows the keyboard layout, so Dvorak works. While you talk the pill shows a scrolling waveform; while the text is written it shows a traveling line. The side buttons are `hotkey.mouse_buttons` and that click is not also sent to the app underneath. The Linux hold-to-talk helper is not used. `gillspeak mac` also restarts a running copy, so an update takes effect.
- **Desktop: paste chord per app on Hyprland.** gillspeak checks the focused window as it pastes, so terminals get Ctrl+Shift+V and everything else gets `paste_chord`. The list is `inject.app_chords`.
- **Desktop: backtrack.** "Scratch that" drops the sentence being spoken, and a value corrected on the spot is replaced ("at 2, actually 3" becomes "at 3", "Thursday sorry Friday" becomes "Friday"). Corrections only apply between two numbers, days or months, so an ordinary "actually" is left alone. Turn them off with `"scratch that"` or `"corrections"` in `rules.disabled_commands`.
- **Desktop: numbered lists.** Say "numbered list", then "first… second…" or "next item" between entries, and optionally "end list". Turn it off with `"numbered list"` in `rules.disabled_commands`.
- **Desktop: snippets.** Add a cue under `[snippets]` in `dictionary.toml`, and saying it inserts the full text exactly as written, line breaks included.
- **Desktop: code-aware dictation.** "snake case user name" becomes `user_name`, with kebab, camel, pascal and constant case too. An identifier ends at punctuation, "end case" or a word like "is", and needs at least two words, so talking about a style leaves it alone. Turn it off with `"code case"` in `rules.disabled_commands`.
- **Desktop: music pauses while you dictate.** Anything playing through MPRIS (Spotify, browsers and most players) pauses when recording starts and resumes when it ends; only what gillspeak paused is resumed. Turn it off with `media.pause_while_recording = false`.
- **Desktop: run the finished text through your own command.** Set `postprocess.command`, such as a local AI model: the text goes to its stdin and its stdout is pasted. If it fails, times out or prints nothing, the text is pasted without it. Off by default, and `--raw` skips it.
- **Desktop: state file and an Omarchy bar widget.** `gillspeakd` writes `idle`, `recording` or `processing` to `$XDG_RUNTIME_DIR/gillspeak-state`, and `contrib/omarchy/bar-widget` shows it in the Omarchy bar.
- **Desktop: live mic levels for an on-screen animation.** While recording, `gillspeakd` publishes 10 ms level frames on `$XDG_RUNTIME_DIR/gillspeak-levels.sock`, in the format Voxtype's visualizer reads, so `voxtype-osd-gtk4 --socket` can draw them. Only you can open the socket, and `osd.enabled = false` turns it off.
- **Android: choose Whistle or Parakeet for speech recognition.** Download either model under *Speech and understanding* and use it for dictation and voice commands. Whistle is a 16.9 MB on-device model; Parakeet remains the default, and existing downloads are preserved.
- **Agent watch face (preview).** A Wear OS watch face that tracks your coding agents: Claude Code's progress through its plan on an orange arc, Codex's on a blue one, chips for each agent and the tasks finished today, and an amber ring with a *Needs you* pill when an agent waits for an answer. `gillspeak agents` adds Claude Code hooks and a Codex `notify` program that record progress locally, and `gillspeak agents serve` shares a summary on the local network, behind a token. The watch app (`android/watch`) provides the face's complications; the face (`android/watchface`) is Watch Face Format XML. Not yet tried on a watch. See [docs/agent-watch-face.md](docs/agent-watch-face.md).
- **Android: the side button can dictate.** A new choice under *Speech and understanding → Holding the side button*: "Dictates" types what you say into the text field you were in, like tapping the bubble, but it stops by itself when you stop talking, so there's no second tap. "Gives a command" stays the default.
- **Android voice keyboard (experimental)** in `android/`: hold or tap the mic, and Gemini transcribes and cleans the audio in one request with the `clean_v2` prompt. The rules and validator are ported to Kotlin, with the rules-cleaned transcript as the fallback. Audio leaves the device on Android; there is no on-device speech recognition yet. A floating "G" bubble works over any keyboard (accessibility service): hold or tap to dictate, a red pill with a live waveform while recording, draggable and resizable. See [android/README.md](android/README.md).
- **Android voice commands from the side button.** Choose gillspeak as the digital assistant app and holding the side button opens it over whatever is on screen: the screen dims, a teal wave runs out of the side button round the edge, and the bubble listens until you stop talking. It opens apps, sets timers and alarms, turns the torch on or off, controls media, gets directions and searches the web; texts and calls open Messages or Phone filled in for you to send. Commands are matched by rules on the phone (only a fixed list ever runs), with whichever speech engine you chose. See "Voice commands" in [android/README.md](android/README.md).
- **Android: add calendar events by voice.** "Add dentist tomorrow at 3 to my calendar" opens the calendar's new-event screen with the title, day and time filled in; nothing is saved until you tap Save, and no calendar permission is needed. Gemma handles other phrasings ("put lunch with Mum in the diary for Sunday at noon").
- **Android: Gemma 4 E2B on the phone.** An optional 2.6 GB download (pinned, SHA256-checked) of Google's Gemma 4 E2B, run on the GPU with LiteRT-LM. It understands voice commands the rules miss ("chuck on the torch", "give me twenty minutes for the pasta") in about 0.4 s on a Galaxy S25; Gemma only names the action and copies the words, the same tested code as the rules works out the numbers, and anything it chose waits for a tap. It can also polish Local dictation (off by default), behind the same gate and validator as the Groq clean-up. Nothing leaves the phone. See [docs/android-on-device-ai.md](docs/android-on-device-ai.md) and [ROADMAP.md](ROADMAP.md).
- **Signed Android release APKs.** `assembleRelease` signs with a keystore configured in the git-ignored `local.properties`; APKs are attached to GitHub releases, never committed. See "Release a signed APK" in [android/README.md](android/README.md).

### Fixed
- **Desktop: gillspeakd no longer freezes when a recording ends.** Stopping the microphone stream could hang forever on PipeWire's ALSA plugin, leaving the daemon unresponsive with the mic open. It now aborts the stream instead.
- **Desktop: the Parakeet model downloads again.** Upstream re-uploaded the Parakeet v3 archive on 2026-11-07, so `gillspeak download-models` failed its SHA256 check. The pin now matches the new file.
- **Android: "The microphone is busy in another app"** instead of "No speech heard" when another app holds the microphone (Android records zeros then).
- **Android: opening an app by voice no longer waits ~6 s** while every installed app's name is read; the list is read ahead of time and kept.
- **Android: the validator rejects output in a writing system the input didn't use** (Gemma once swapped an English word for Hindi mid-sentence).

### Removed
- **Android: no API key is built into the app.** `gemini.apiKey` and `groq.apiKey` in `local.properties` are no longer read; Gemini and Groq use only the key you paste into the app.

## [0.5.1] - 2026-09-27

Fixes from an independent review (Codex, `gpt-6-astra`, high effort). Every fix has a regression test that fails on 0.5.0.

### Fixed
- **Pastes could vanish during hold-to-talk.** A dictation finishing while Right Ctrl + Right Alt were held (recording the next one, or after the 5-minute auto-stop) pasted as Ctrl+Alt+V. `murmur-keyd` now also reports when the chord is physically down/up, and murmurd holds pastes until it's released. **Re-run `scripts/install-keyd.sh`** (`murmur doctor` reminds you).
- **Truncated clean-up was pasted as if complete.** Gemini output that hit its token limit (`MAX_TOKENS`) is now treated as a failure, and the full rules-cleaned transcript is pasted instead.
- **The number check accepted changed values.** "250" counted as present in "1250"; numbers must now match as whole tokens (spaced digits and times like "6 45" → "6:45" are still accepted).
- **Dictated numbers were stored in history metadata and logs** (`rejected:missing_number:0412…`), surviving `keep_days = 0`. Reasons are now value-free codes, and existing rows are scrubbed on the next purge.
- **History retention only ran at startup or after a dictation.** It now runs hourly, and immediately on `murmur reload`.
- **`hold_to_talk = false` + `murmur reload` didn't turn hold-to-talk off** (nor did changing `keyd_socket`). Reload now starts, stops or re-points the listener.
- **A rotated API key in `~/.config/murmur/env` was ignored until restart**: the service imported the file into its environment at startup. The unit no longer does (murmurd reads the file itself); re-run the setup script, or delete the `EnvironmentFile=` line from `~/.config/systemd/user/murmurd.service`.
- **Overlapping pastes** (`murmur paste-last` while a dictation finished) could paste the wrong text and corrupt clipboard restore. Pastes are now serialized.
- **An unexpected error in clean-up lost the whole dictation**; it now falls back to the rules text like every other failure. Malformed proxy responses are reported as clean-up errors.
- **A microphone that failed to start leaked its audio stream** on every retry.

## [0.5.0] - 2026-09-27

### Added
- Hold-to-talk on **Right Ctrl + Right Alt**: hold to record, release to paste; a third key (Ctrl+Alt+T…) cancels. Powered by `murmur-keyd`, a small root helper that reads the keyboards and passes murmurd only start/end/cancel events over a private socket. Installed by `scripts/install-keyd.sh` (also run by the setup script); configured under `[hotkey]`.
- `murmur doctor` checks the hold-to-talk helper, warns when its root-owned copy is older than the installed package, and warns when `/dev/input` devices are readable by every user.
- `murmur eval --delay` (default 4 s) spaces requests for free-tier keys; on HTTP 429 it waits 30 s and retries once, then stops instead of sending the rest.
- `scripts/uninstall.sh` (`--purge` also removes config, history, models and the stored key).
- `scripts/ptt-portal-test.py`, a diagnostic for GNOME's GlobalShortcuts portal press/release signals.
- MIT license, CI (lint, Python 3.12–3.14, Fedora container), contributing guide, security policy, issue templates.

### Changed
- Clean-up prompt `clean_v2`: explicit self-correction markers ("let me rephrase", "make that"…), number formatting ($4,250, 15,000, 9:30; small counts stay as words), proper-noun and acronym capitalisation, and preferred spellings matched case-insensitively. Eval pass rate with `gemini-3.5-flash-lite`: 84.5% (v1) → 96.6% (v2), above the 95% bar.
- Rejected LLM output and empty transcripts are logged without their text; the text is at DEBUG level only.
- Default model is `gemini-3.5-flash-lite` (was the `gemini-flash-lite-latest` alias).
- `audio.keep_mic_open` defaults to `false`: the microphone is only open while dictating.
- The eval set ships inside the package, so `murmur eval` works from an installed tool.

### Fixed
- Hold-to-talk pasted nothing when one key was released before the other (the paste arrived as Ctrl+Alt+V).
- `murmur-keyd` could spin at 100% CPU if a device read returned end-of-file.
- The Gemini connection wasn't pre-warmed during the first five minutes after boot (a never-used cleaner looked recently used), so the first dictation paid for the TLS handshake.
- Notification sounds could be garbage-collected before they finished playing.
- Empty transcripts and hold events are now logged instead of disappearing silently.
- Three eval cases could not be passed by a correct answer (case-sensitive "milk"/"summarise" at the start of a line; "Parakeet model" forbidden case-insensitively). `must_contain` entries may now list alternatives.

## [0.4.0] - 2026-09-26

### Added
- First release: `murmurd` daemon with warm Parakeet-TDT 0.6B v3 ASR (sherpa-onnx), Silero VAD trimming, rules clean-up, LLM gate, Gemini Flash-Lite clean-up with validator and rules fallback, Wayland/X11 injection with clipboard restore, SQLite history, `murmur` CLI, SHA256-pinned model downloads, Fedora setup script.

[0.5.1]: https://github.com/hkgill/gillspeak/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/hkgill/gillspeak/compare/17bd954...v0.5.0
[0.4.0]: https://github.com/hkgill/gillspeak/commit/17bd954
