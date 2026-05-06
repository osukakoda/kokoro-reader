# Session Log

Chronological record of every significant change to Kokoro Reader.

---

## 2026-05-06

### What changed

**Selected-text capture via Automator (osascript debugging)**
- Root cause of repeated `syntax error: Expected end of line, etc. but found class name. (-2741)`: any AppleScript class name (e.g. `UI element`, `application process`) in scripts passed via `-e` flags causes the parser to abort. The script was syntactically correct — the problem was the delivery mechanism, not the logic.
- Second blocker: `osascript /dev/stdin` returns `I/O error (bummers)` in Automator context because the shell's stdin fd is wired to the workflow input pipe, not a terminal.
- Fix: Created `get_selection.py` — writes the AppleScript to `/tmp/kokoro_ax.applescript`, runs `osascript /tmp/kokoro_ax.applescript`, deletes the temp file in a `finally` block. No `-e` flags, no stdin. Class-name parse error is impossible.

**`get_selection.py` (new file)**
- Python helper called by the Automator workflow shell script.
- Reads `AXSelectedText` from the frontmost app via `AXFocusedUIElement`.
- Returns empty string for apps that don't expose `AXSelectedText` (Electron, Chrome, Arc, etc.).
- Debug version shipped first to confirm text capture; stripped to production version once confirmed working.

**Automator workflow shell script updated**
- Now calls `python3.11 get_selection.py` instead of inline osascript.
- Writes selected text (or empty string) to `/tmp/kokoro-play-text-<timestamp>-<pid>-<random>`.
- Debug version (with `exec > /tmp/kokoro-workflow-debug.log 2>&1` and `set -x`) shipped first; stripped to production version once confirmed working.

**Pause/resume fix in `kokoro_reader.py`**
- Bug: resuming after pause replayed the full sentence from the start.
- Fix: at pause time, compute `sample_pos = int(elapsed * sample_rate)`, slice `buf[sample_pos:]`, apply 5 ms fade-in ramp to the sliced buffer to prevent click, shift word timings by subtracting elapsed time. The trimmed buffer is queued as the resume item.

**`CLAUDE.md` updated**
- Added `get_selection.py` to the file map.
- Updated "How the Trigger Works" to describe the AX selection pipeline.
- Corrected inter-chunk gap to "none (removed)".

### Why
The selected-text pipeline was broken due to two separate osascript/Automator constraints. Both are now solved. Pause/resume was replaying from the sentence start due to saving the full buffer as the resume item rather than the trimmed post-pause slice.

### Current status
Text selection confirmed working end-to-end. Pause/resume confirmed working — resumes mid-sentence correctly across multiple selections. Progress bar drift noted as a known issue (deferred).

---

## 2026-05-05
### What changed
Full rewrite of `kokoro_reader.py` and updated Automator workflow script.

**Engine**
- Removed 80 ms inter-chunk silence gap; fade in/out (5 ms) retained to prevent clicks.
- Added `skip_to(idx)` method: tears down current playback and restarts from a specific sentence index.

**Trigger mechanism**
- Automator workflow: removed clipboard fallback; now always writes a timestamped `/tmp/kokoro-play-text-…` file (empty if nothing was selected). This lets the app distinguish "shortcut fired with no selection" from "no shortcut fired".
- `_poll_trigger` changed to poll directly for `/tmp/kokoro-play-text-*` files — the old `/tmp/kokoro-play-trigger` sentinel file is no longer used.
- New `_handle_trigger(text)` method: non-empty text → load and play; empty + something loaded → resume if paused; empty + nothing loaded → show "Select some text to get started".

**Playback**
- Speed list changed to `[0.9, 1.0, 1.1, 1.25, 1.5]`.
- Skip back/forward now time-based (±3 s) via word-count estimation rather than sentence-count based.

**UI**
- Progress section reduced to a pure 4 px bar strip (10 px tall frame).
- Timestamps (elapsed / total) moved into the controls row: `[0:00] [avatar] [«] [▶] [»] [4:32] [1.0×]`.
- Settings icon changed from sliders to a gear.
- Initial content area message: "Select some text to get started".
- `×` button now hides the window (`withdraw`) instead of quitting; app keeps running and polling.
- Added `_truly_quit()` bound to Settings → Quit and ⌘Q.
- Settings menu simplified to: Voice picker, Default Speed, Quit.

**Window**
- Total window height reduced from 199 px to 177 px (timestamps moved out of progress section).
- Poll timer changed from 200 ms to 100 ms initial delay at startup to catch trigger files written just before launch.

### Why
Reliability and UX pass: trigger should read selection (not clipboard), skip should feel temporal, timestamps belong with the transport controls, and × should never kill the background reader.

### Current status
Syntax clean; ready for live testing.

---

## 2026-04-01
### What changed
Initial project setup. Downloaded the Kokoro ONNX model (`kokoro-v1.0.onnx`) and voices file (`voices-v1.0.bin`) to `~/.kokoro/`. Installed `kokoro-onnx` and `sounddevice` via pip.

### Why
Needed a local, offline TTS engine. Kokoro-onnx provides high-quality neural voices without cloud dependency or API costs.

### Current status
Model loaded and producing audio from a test string.

---

## 2026-04-02
### What changed
First working script. Reads a hardcoded string, synthesises with `bm_lewis` at speed 1.0, plays through `sounddevice`.

### Why
Proof of concept before building any UI or trigger mechanism.

### Current status
Basic playback working end-to-end.

---

## 2026-04-05
### What changed
Automator workflow created at `~/Library/Services/SpeakClipboard.workflow`. Shell script inside writes `/tmp/kokoro-play-trigger`. Assigned initial shortcut ⌘⇧S in System Settings.

### Why
Needed a system-wide trigger that works in any app. Automator Services are the standard macOS approach without requiring a third-party daemon.

### Current status
Trigger fires; app detects the file and reads clipboard.

---

## 2026-04-07
### What changed
Built the UI — initial version was Speechify-inspired with a prominent waveform area, progress bar, and large play/pause button.

### Why
Wanted visual feedback: current status, voice label, and playback controls.

### Current status
UI functional but felt too heavy for a background utility.

---

## 2026-04-09
### What changed
UI redesigned to a minimal floating panel. Removed waveform and progress bar. Kept: status label, play/pause button, stop button, voice name.

### Why
App is a background utility — a large UI is intrusive. Minimal panel stays out of the way.

### Current status
Minimal UI in place.

---

## 2026-04-10
### What changed
Applied Work Sans font (loaded from system or bundled TTF). Added Lucide icons (SVG paths rendered via PIL onto tkinter canvases) for play, pause, and stop buttons.

### Why
Default tkinter font and button symbols look dated. Work Sans is clean and modern; Lucide icons are consistent and recognisable.

### Current status
UI looks polished.

---

## 2026-04-12
### What changed
Installed `skhd` (a macOS hotkey daemon) to test an alternative trigger method.

### Why
Explored whether skhd could replace Automator for lower-latency shortcut response.

### Current status
skhd worked but added a background daemon dependency. Removed — Automator is simpler and has no extra install requirement.

---

## 2026-04-13
### What changed
Removed all clipboard polling from `kokoro_reader.py`. App now only reads clipboard when the trigger file appears.

### Why
Periodic clipboard polling consumed unnecessary CPU and could accidentally trigger reads mid-sentence if the user copied something. Trigger-file approach is explicit and zero-cost when idle.

### Current status
App is idle-friendly; no background polling.

---

## 2026-04-15
### What changed
Rewrote the playback engine. Chunked synthesis: text split at sentence boundaries into ~800-char segments, each synthesised and played in sequence with 5 ms fade in/out and 80 ms inter-chunk gap.

### Why
Original approach synthesised the full text before playing — caused multi-second latency on long passages. Chunked approach starts audio within ~1 s regardless of text length.

### Current status
Playback latency greatly reduced. Engine reliability being monitored.

---

## 2026-04-17
### What changed
App icon created with `make_icon.py`. Generated `KokoroReader.iconset/` PNGs and compiled to `KokoroReader.icns`. Applied to `Kokoro Reader.app` bundle.

### Why
Default Python app icon in Dock is confusing when multiple scripts are running.

### Current status
Icon file exists and is applied to the bundle. Does not always appear in Dock on first launch (see known-issues.md).

---

## 2026-04-18
### What changed
Shortcut changed from ⌘⇧S → ⌃⌥⌘K.

### Why
⌘⇧S conflicted with Save As in most apps.

### Current status
⌃⌥⌘K in use.

---

## 2026-04-20
### What changed
Shortcut changed from ⌃⌥⌘K → ⇧⌘J.

### Why
⌃⌥⌘K felt awkward to chord with one hand.

### Current status
⇧⌘J in use.

---

## 2026-04-22
### What changed
Shortcut changed from ⇧⌘J → ⌃⌥⌘R (current).

### Why
⇧⌘J conflicted with "Reply" in Mail and some note-taking apps.

### Current status
⌃⌥⌘R confirmed working. No known conflicts.

---

## 2026-05-05
### What changed
Created project documentation: `CLAUDE.md`, `docs/session-log.md`, `docs/decisions.md`, `docs/known-issues.md`, `docs/roadmap.md`.

### Why
Persistent context for Claude Code sessions — restores full project understanding instantly without re-explaining history.

### Current status
Documentation in place.
