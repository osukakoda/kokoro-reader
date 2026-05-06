# Roadmap

Possible future improvements. Nothing here is committed — these are ideas to evaluate when the core app is stable.

---

## Near-term

### Fix playback engine reliability
The chunked playback engine occasionally stalls. Rewriting with a proper `queue.Queue`-based producer/consumer model is the highest priority before any new features.

### Fix Dock icon
Verify `Info.plist` and bundle structure so the custom icon appears consistently.

---

## Quality of Life

### Speed presets in UI
Add buttons or a slider for common speeds: 0.9×, 1.0×, 1.1×, 1.25×. The `kokoro-onnx` API accepts a speed parameter — this is a small change.

### Voice switcher in UI
A dropdown to switch between Kokoro voices without editing source code. Would need a voices manifest (name → voice ID mapping).

### Pause/resume mid-chunk
Currently stop discards the current chunk. A true pause would halt `sounddevice` playback mid-buffer and resume from the same position.

---

## Packaging & Distribution

### PyInstaller packaging
Bundle `kokoro_reader.py`, the model files, and all dependencies into a standalone `.app` that doesn't require Python 3.11 to be installed. Removes the setup friction for other users.

### Setup script
A single shell script (`install.sh`) that:
1. Installs Python 3.11 if needed
2. Installs pip dependencies
3. Downloads model files to `~/.kokoro/`
4. Installs the Automator workflow
5. Opens System Settings to the right pane for shortcut confirmation

### GitHub release
Publish the project publicly with the setup script, a README, and a packaged `.app`. Useful for other macOS users who want offline TTS.

---

## Longer Term

### Multi-language / multi-voice support
Kokoro supports several languages. Could detect clipboard language and select the appropriate voice automatically.

### Reading queue
Queue multiple clipboard captures so the user can copy several passages and have them read in sequence.

### Menu bar integration
Replace the floating window with a menu bar icon. Cleaner for a background utility — no floating window to manage.
