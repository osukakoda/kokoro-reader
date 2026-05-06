# Design & Technical Decisions

---

## Why Kokoro over macOS `say`

`say` uses macOS's built-in speech synthesis, which is serviceable but sounds robotic on longer text. Kokoro-onnx produces noticeably more natural prosody, especially at sentence boundaries. It also runs fully offline with no API key, and the ONNX runtime means it's fast enough on Apple Silicon for near-real-time chunked synthesis.

---

## Why `bm_lewis` voice

Auditioned several Kokoro voices. `bm_lewis` (British Male) has the most natural cadence for long-form reading — it handles varied punctuation and sentence lengths well without the over-emphasis that some voices exhibit. Speed 1.0 is comfortable; no need to adjust.

---

## Why trigger file over clipboard polling

**Clipboard polling** (reading the clipboard on a timer) was the first implementation. Problems:
- Burned ~1–2% CPU even when idle.
- Any copy action — not just intentional "read this" copies — could trigger playback mid-session.
- Hard to debounce reliably.

**Trigger file approach**: the Automator service writes `/tmp/kokoro-play-trigger`. The app polls for that file every 200 ms. This is zero-cost (filesystem stat is negligible), explicit (only fires when the user presses the shortcut), and easy to reason about.

---

## Why tkinter over a web UI

Options considered: tkinter, PyQt/PySide, Electron/web, SwiftUI.

- **tkinter** is in the Python standard library — no extra install, no bundling complexity.
- The UI is minimal (status label + two buttons) and doesn't justify a heavier framework.
- A web UI would require a local HTTP server, a browser window, and JS — excessive for a background utility.
- SwiftUI would mean rewriting everything in Swift, which wasn't warranted at this stage.

---

## Why no word highlighting

Word highlighting requires word-level timestamp data from the TTS engine. Kokoro-onnx does not expose per-word timing; it returns raw audio. Reverse-engineering timing from audio would add significant complexity for a feature that's nice-to-have, not essential.

---

## Why no subtitles

A floating subtitle overlay would need to track playback position precisely and display text in sync with audio. Same root problem as word highlighting (no timing data) plus the added challenge of positioning a transparent overlay above all other windows. Kept out of scope to keep the app simple and reliable.

---

## Shortcut History

| Shortcut | Period | Reason changed |
|---|---|---|
| ⌘⇧S | Initial | Conflicted with Save As in almost every app |
| ⌃⌥⌘K | April 2026 | Awkward to chord one-handed |
| ⇧⌘J | April 2026 | Conflicted with Reply in Mail and note-taking apps |
| ⌃⌥⌘R | Current | No known conflicts; comfortable chord |

The pattern has been: start with something memorable, discover a conflict in daily use, move to a less common modifier combination. ⌃⌥⌘ (Control + Option + Command) as a triple-modifier prefix is rarely claimed by apps, making it a reliable namespace for custom shortcuts.
