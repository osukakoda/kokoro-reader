#!/opt/homebrew/bin/python3.11
"""Print the selected text from the frontmost app via macOS Accessibility API.

Called by the Automator workflow; output is written to a trigger file that
kokoro_reader.py polls.  Returns empty string (exit 0) if nothing is selected
or if the frontmost app does not expose AXSelectedText (e.g. Electron apps).
"""

import subprocess
import sys

SCRIPT = """\
tell application "System Events"
  try
    set frontApp to first process whose frontmost is true
    set axFocused to value of attribute "AXFocusedUIElement" of frontApp
    set selText to value of attribute "AXSelectedText" of axFocused
    if selText is missing value then
      return ""
    end if
    return selText
  on error
    return ""
  end try
end tell
"""

_TMP = "/tmp/kokoro_ax.applescript"
try:
    with open(_TMP, "w") as _f:
        _f.write(SCRIPT)
    r = subprocess.run(["osascript", _TMP], capture_output=True, text=True)
finally:
    try:
        import os; os.unlink(_TMP)
    except OSError:
        pass

raw = r.stdout.strip()
result = "" if raw == "missing value" else raw
sys.stdout.write(result)
