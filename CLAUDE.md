# Kokoro Reader

A Speechify-style macOS text-to-speech app. Reads clipboard content aloud using the Kokoro neural TTS engine via a global keyboard shortcut.

## Tech Stack

| Layer | Choice |
|---|---|
| Language | Python 3.11 |
| TTS engine | kokoro-onnx |
| Audio output | sounddevice |
| UI | tkinter |
| Font | Work Sans |
| Icons | Lucide (SVG, rendered via PIL) |

## File Map

```
kokoro-reader/
├── CLAUDE.md                    ← this file
├── kokoro_reader.py             ← main app: UI, playback engine, trigger watcher
├── get_selection.py             ← AX helper: gets selected text, called by Automator workflow
├── make_icon.py                 ← script that generated KokoroReader.icns
├── KokoroReader.icns            ← app icon
├── KokoroReader.iconset/        ← source PNGs for the icon
├── Kokoro Reader.app/           ← macOS app bundle (wraps kokoro_reader.py)
└── docs/
    ├── session-log.md           ← chronological change log
    ├── decisions.md             ← design and technical decision record
    ├── known-issues.md          ← outstanding bugs and limitations
    └── roadmap.md               ← future improvements (not committed)

~/.kokoro/                       ← Kokoro model files (kokoro-v1.0.onnx, voices-v1.0.bin)
~/Library/Services/SpeakClipboard.workflow  ← Automator service (global shortcut trigger)
```

## Keyboard Shortcut

**⌃⌥⌘R** — triggers the Automator service, which captures selected text and writes a timestamped trigger file that the app polls.

## How the Trigger Works

1. User presses ⌃⌥⌘R anywhere in macOS.
2. Automator service runs a shell script that calls `get_selection.py`.
3. `get_selection.py` reads `AXSelectedText` from the frontmost app via the macOS Accessibility API (writes AppleScript to a temp file, runs `osascript`, deletes temp file).
4. The shell script writes the result (may be empty) to `/tmp/kokoro-play-text-<timestamp>-<pid>-<random>`.
5. `kokoro_reader.py` polls `glob("/tmp/kokoro-play-text-*")` every 200 ms.
6. On detection: delete the file; non-empty → load text and play; empty + something loaded → resume if paused; empty + nothing loaded → show "Select some text to get started".

No clipboard access. Electron/Chrome apps that don't expose `AXSelectedText` return an empty trigger — shortcut acts as play/pause if something is already loaded.

## How to Launch

```bash
# From terminal
python3.11 /Users/oscarabizanda/code-projects/kokoro-reader/kokoro_reader.py

# Or double-click
open "/Users/oscarabizanda/code-projects/kokoro-reader/Kokoro Reader.app"
```

The app runs as a background process with a minimal floating UI. It must be running for the shortcut to work.

## Playback Configuration

| Setting | Value |
|---|---|
| Voice | `bm_lewis` |
| Speed | `1.0` |
| Chunk size | ~800 chars, split at sentence boundaries |
| Audio fade in/out | 5 ms |
| Inter-chunk gap | none (removed) |

## Constraints and Decisions Already Made

- **No clipboard polling.** Trigger file only — avoids runaway CPU and unintended reads.
- **No word highlighting.** Out of scope; would require sentence-level alignment data.
- **No subtitles / transcript overlay.** Kept out to maintain minimal UI.
- **Voice fixed to `bm_lewis`.** Consistent, natural-sounding British male voice.
- **Chunk size ~800 chars.** Balances latency (smaller = faster first audio) against prosody (larger = more natural sentence flow).
- **tkinter UI.** Avoids a web server dependency; native enough for a background utility.

## After Making Changes

- If the Automator workflow is updated, the shortcut must be re-confirmed in **System Settings → Keyboard → Keyboard Shortcuts → Services**.
- No build step required — the app runs directly from source.
- See `docs/session-log.md` to record what you changed and why.
