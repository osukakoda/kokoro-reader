#!/opt/homebrew/bin/python3.11
"""Generate Kokoro Reader.icns from scratch using Pillow.

Design:
  - macOS squircle background in #0f0f0f
  - 9-bar audio waveform centred on the canvas in #5561ff
  - Bars have pill-shaped (fully-rounded) caps
  - Heights follow a double-peak wave for visual interest
"""

import math
import os
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

from PIL import Image, ImageDraw

# ── design constants (all relative to canvas size) ────────────────────────────

BG        = (15,  15,  15, 255)   # #0f0f0f
ACCENT    = (85,  97, 255, 255)   # #5561ff

# Squircle corner radius as a fraction of icon size
CORNER_R  = 0.225   # matches macOS Big Sur grid

# Bar layout (fractions of icon size)
BAR_W_F   = 0.048   # bar width
BAR_GAP_F = 0.022   # gap between bars
BAR_CY_F  = 0.50    # vertical centre

# Bar heights (fraction of icon size) — 9 bars, double-peak shape
BAR_HEIGHTS = [0.16, 0.30, 0.50, 0.37, 0.62, 0.37, 0.50, 0.30, 0.16]
N_BARS      = len(BAR_HEIGHTS)


# ── render ─────────────────────────────────────────────────────────────────────

def render(size: int) -> Image.Image:
    img  = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Squircle background
    r = int(size * CORNER_R)
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=r, fill=BG)

    bar_w = size * BAR_W_F
    gap   = size * BAR_GAP_F
    step  = bar_w + gap

    total_w = N_BARS * bar_w + (N_BARS - 1) * gap
    x0      = (size - total_w) / 2
    cy      = size * BAR_CY_F

    for i, hf in enumerate(BAR_HEIGHTS):
        h     = size * hf
        x     = x0 + i * step
        half  = bar_w / 2
        rad   = int(half)          # pill cap radius = half bar width

        x1 = x
        x2 = x + bar_w
        y1 = cy - h / 2
        y2 = cy + h / 2

        # Ensure minimum drawable height (avoid degenerate rects at tiny sizes)
        if y2 - y1 < 2:
            y1 = cy - 1
            y2 = cy + 1

        draw.rounded_rectangle(
            [x1, y1, x2, y2],
            radius=rad,
            fill=ACCENT,
        )

    return img


# ── iconset + icns ─────────────────────────────────────────────────────────────

ICONSET_SIZES = [
    ("icon_16x16.png",       16,  1),
    ("icon_16x16@2x.png",    16,  2),
    ("icon_32x32.png",       32,  1),
    ("icon_32x32@2x.png",    32,  2),
    ("icon_128x128.png",     128, 1),
    ("icon_128x128@2x.png",  128, 2),
    ("icon_256x256.png",     256, 1),
    ("icon_256x256@2x.png",  256, 2),
    ("icon_512x512.png",     512, 1),
    ("icon_512x512@2x.png",  512, 2),
]


def build_icns(out_dir: Path) -> Path:
    iconset_dir = out_dir / "KokoroReader.iconset"
    iconset_dir.mkdir(parents=True, exist_ok=True)

    # Render once at 1024 then downscale — keeps crisp detail at each size
    cache: dict[int, Image.Image] = {}

    for filename, logical, scale in ICONSET_SIZES:
        px = logical * scale
        if px not in cache:
            cache[px] = render(px)
        cache[px].save(iconset_dir / filename, "PNG")
        print(f"  wrote {filename}  ({px}×{px}px)")

    icns_path = out_dir / "KokoroReader.icns"
    subprocess.run(
        ["iconutil", "-c", "icns", str(iconset_dir), "-o", str(icns_path)],
        check=True,
    )
    print(f"\n  .icns → {icns_path}")
    return icns_path


# ── apply to app bundle ────────────────────────────────────────────────────────

def apply_to_bundle(icns_path: Path, bundle: Path):
    resources = bundle / "Contents" / "Resources"
    resources.mkdir(parents=True, exist_ok=True)

    dest = resources / "KokoroReader.icns"
    shutil.copy2(icns_path, dest)
    print(f"  copied to {dest}")

    # Update Info.plist to point at the new icon file
    plist = bundle / "Contents" / "Info.plist"
    if plist.exists():
        # Use PlistBuddy to set/add CFBundleIconFile
        subprocess.run(
            ["/usr/libexec/PlistBuddy", "-c",
             "Set :CFBundleIconFile KokoroReader", str(plist)],
            capture_output=True,
        )
        # If the key didn't exist, Add it
        r = subprocess.run(
            ["/usr/libexec/PlistBuddy", "-c",
             "Print :CFBundleIconFile", str(plist)],
            capture_output=True, text=True,
        )
        if "KokoroReader" not in r.stdout:
            subprocess.run(
                ["/usr/libexec/PlistBuddy", "-c",
                 "Add :CFBundleIconFile string KokoroReader", str(plist)],
                check=True,
            )
        print("  set CFBundleIconFile = KokoroReader in Info.plist")

    # Force Finder / Dock to refresh the icon cache for this bundle
    subprocess.run(
        ["touch", str(bundle)],
        check=True,
    )
    subprocess.run(
        ["killall", "Dock"],
        capture_output=True,   # don't fail if Dock isn't running
    )
    print("  Dock restarted to refresh icon cache")


# ── main ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    here   = Path(__file__).parent
    bundle = here / "Kokoro Reader.app"

    print("Rendering icon sizes…")
    icns = build_icns(here)

    if bundle.exists():
        print("\nApplying icon to app bundle…")
        apply_to_bundle(icns, bundle)
    else:
        print(f"\nBundle not found at {bundle} — .icns saved to {icns}")

    print("\nDone.")
