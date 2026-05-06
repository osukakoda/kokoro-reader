# Known Issues

---

## Playback Engine Reliability

**Status:** Addressed (2026-05-05)

Engine rewritten with a clean `queue.Queue(maxsize=2)` producer/consumer model. Each `load()` / `skip_to()` allocates fresh `stop` and `queue` objects so old threads exit without touching new state. Pause/resume uses a shared event that survives re-launches. Inter-chunk silence gap removed (was 80 ms); 5 ms fade in/out remains to prevent clicks.

Monitor in use for any remaining stalls.

---

## App Icon Not Showing in Dock

**Status:** Intermittent

`KokoroReader.icns` is applied to the app bundle, but on some launches the Dock shows the generic Python feather icon instead of the custom icon.

**Suspected cause:** macOS caches app icons aggressively. The bundle may not be correctly structured (missing `CFBundleIconFile` in `Info.plist`, or the `.app` was created without a proper `Contents/Resources/` layout).

**Workaround:**
```bash
killall Dock
# or
touch "/Users/oscarabizanda/code-projects/kokoro-reader/Kokoro Reader.app"
```

**Next step:** Verify `Info.plist` has `CFBundleIconFile` set to `KokoroReader` and that the `.icns` is copied to `Contents/Resources/`.

---

## Progress Bar Drifts Out of Sync

**Status:** Known / deferred

The 4 px progress bar does not accurately track playback position. It drifts — most visibly after a pause/resume cycle or a skip.

**Suspected cause:** Progress is estimated from word counts and a fixed words-per-minute rate rather than actual sample position. The estimate accumulates error over time. After the pause/resume buffer-trim fix, the UI's elapsed counter is no longer reset on resume, so the bar and the audio can be in different states after a pause.

**Next step:** Drive the progress bar from the actual sample offset reported by `sounddevice` (or a monotonic timer reset at each resume point) rather than the word-count estimate.

---

## Shortcut Requires Manual Re-confirmation After Workflow Updates

**Status:** By design (macOS limitation)

Every time the Automator workflow is saved and re-exported, macOS treats it as a new service and disables the keyboard shortcut assignment. The shortcut must be re-enabled manually in:

**System Settings → Keyboard → Keyboard Shortcuts → Services → Text → SpeakClipboard**

**Workaround:** After any workflow change, open System Settings and re-tick the shortcut.

**Note:** This is a macOS sandboxing behaviour — there is no programmatic workaround without a signed app or a different trigger mechanism.
