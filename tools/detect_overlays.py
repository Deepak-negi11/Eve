#!/usr/bin/env python3
"""Detect on-screen overlay windows on macOS (read-only, defensive).

This is the opposite of a stealth tool: it enumerates the live window list and
flags windows that behave like screen overlays — the pattern proctoring and
anti-cheat tools look for. It reports each suspect window's owning app, PID,
window level, opacity, sharing state, and geometry. It never hides, moves, or
changes any window; it only reads the public Quartz window list.

Run from this project's venv:
    venv/bin/python tools/detect_overlays.py

A window is flagged when it stands above normal application windows in
z-order, or is large yet nearly transparent, or is borderless/off-sharing —
all signs of a heads-up overlay rather than an ordinary document window.
"""

import sys

import Quartz

# NSWindowLevel values (CoreGraphics reports the same numbers Cocoa sets).
NORMAL_LEVEL = 0
FLOATING_LEVEL = 3          # NSFloatingWindowLevel / tornoff menus
STATUS_LEVEL = 25           # NSStatusWindowLevel — common for overlays
# A window below this area is too small to be a meaningful screen overlay.
MIN_OVERLAY_AREA = 120 * 90

SHARING_STATE = {0: 'none', 1: 'readonly', 2: 'readwrite'}


def list_windows():
    options = (Quartz.kCGWindowListOptionOnScreenOnly
               | Quartz.kCGWindowListExcludeDesktopElements)
    return Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or []


def classify(window):
    """Return a list of reasons this window looks like an overlay, or []."""
    reasons = []
    level = int(window.get('kCGWindowLayer', 0))
    alpha = float(window.get('kCGWindowAlpha', 1.0))
    bounds = window.get('kCGWindowBounds', {})
    width = float(bounds.get('Width', 0))
    height = float(bounds.get('Height', 0))
    area = width * height
    sharing = int(window.get('kCGWindowSharingState', 2))

    if area < MIN_OVERLAY_AREA:
        return reasons  # menu-bar extras, tooltips, tiny HUDs: ignore

    if level >= STATUS_LEVEL:
        reasons.append(f'window level {level} (>= status bar level {STATUS_LEVEL})')
    elif level >= FLOATING_LEVEL:
        reasons.append(f'window level {level} (floats above normal windows)')

    if 0.0 < alpha <= 0.6 and area >= MIN_OVERLAY_AREA * 4:
        reasons.append(f'large but {alpha:.0%} opaque (see-through overlay)')

    if sharing == 0:
        reasons.append('sharing state "none" (asks to be left out of screen capture)')

    return reasons


def describe(window, reasons):
    name = window.get('kCGWindowOwnerName', '?')
    pid = window.get('kCGWindowOwnerPID', '?')
    title = window.get('kCGWindowName') or ''
    bounds = window.get('kCGWindowBounds', {})
    box = (f"{int(bounds.get('Width',0))}x{int(bounds.get('Height',0))} "
           f"@({int(bounds.get('X',0))},{int(bounds.get('Y',0))})")
    sharing = SHARING_STATE.get(int(window.get('kCGWindowSharingState', 2)), '?')
    header = f"⚠️  {name}  (PID {pid})"
    if title:
        header += f'  — "{title}"'
    lines = [header,
             f"     level={int(window.get('kCGWindowLayer',0))}  "
             f"alpha={float(window.get('kCGWindowAlpha',1.0)):.2f}  "
             f"sharing={sharing}  size={box}"]
    for reason in reasons:
        lines.append(f"       • {reason}")
    return '\n'.join(lines)


def main():
    windows = list_windows()
    flagged = [(w, classify(w)) for w in windows]
    flagged = [(w, r) for w, r in flagged if r]

    print(f"Scanned {len(windows)} on-screen windows.\n")
    if not flagged:
        print("No overlay-style windows detected.")
        return 0

    print(f"Found {len(flagged)} window(s) that behave like screen overlays:\n")
    for window, reasons in sorted(flagged, key=lambda item: -int(item[0].get('kCGWindowLayer', 0))):
        print(describe(window, reasons))
        print()
    print("These are read from the public window list. 'sharing=none' means the")
    print("app asked macOS to leave it out of screen recordings — exactly what an")
    print("overlay/anti-detection tool does, and what a proctor would flag.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
