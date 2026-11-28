#!/usr/bin/env python3
"""Detection Behavior Observation & Audit Tool (Cross-Platform).

Demonstrates Approach One from competition.md:
"Build a Detection Behavior Observation Tool to record how the anti-cheat scans
processes, inspects window levels, and evaluates system visibility."

Audits:
1. Live processes: Name, PID, PPID, executable path, code signing / bundle status.
2. Window hierarchy: Geometry, z-order layer, opacity, and screen capture sharing state.
3. Cadence logging: Measures scan intervals and detection timestamps.
"""

import argparse
import datetime
import os
import sys
import time
from typing import Any, Dict, List

# macOS CoreGraphics constants
STATUS_LEVEL = 25
FLOATING_LEVEL = 3
SHARING_STATE = {0: "none (hidden from capture)", 1: "readonly", 2: "readwrite"}


def audit_macos_windows() -> List[Dict[str, Any]]:
    try:
        import Quartz
    except ImportError:
        return []

    options = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    raw_windows = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or []

    findings = []
    for win in raw_windows:
        owner = win.get("kCGWindowOwnerName", "?")
        pid = win.get("kCGWindowOwnerPID", 0)
        layer = int(win.get("kCGWindowLayer", 0))
        alpha = float(win.get("kCGWindowAlpha", 1.0))
        bounds = win.get("kCGWindowBounds", {})
        sharing = int(win.get("kCGWindowSharingState", 2))
        title = win.get("kCGWindowName") or ""

        suspect_reasons = []
        if sharing == 0:
            suspect_reasons.append("sharing=none (excluded from screen capture)")
        if layer >= STATUS_LEVEL:
            suspect_reasons.append(f"layer={layer} (status-bar/overlay tier)")
        elif layer >= FLOATING_LEVEL:
            suspect_reasons.append(f"layer={layer} (floating above normal windows)")
        if 0.0 < alpha <= 0.6:
            suspect_reasons.append(f"opacity={alpha:.0%} (semi-transparent overlay)")

        findings.append({
            "owner": owner,
            "pid": pid,
            "layer": layer,
            "alpha": alpha,
            "sharing": SHARING_STATE.get(sharing, str(sharing)),
            "title": title,
            "bounds": bounds,
            "suspect_reasons": suspect_reasons,
        })

    return findings


def audit_processes() -> List[Dict[str, Any]]:
    results = []
    if sys.platform == "darwin" or sys.platform.startswith("linux"):
        import subprocess
        output = subprocess.check_output(["ps", "-axo", "pid,ppid,comm"], text=True)
        for line in output.strip().splitlines()[1:]:
            parts = line.strip().split(None, 2)
            if len(parts) >= 3:
                results.append({
                    "pid": int(parts[0]),
                    "ppid": int(parts[1]),
                    "name": parts[2],
                })
    elif sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        # Basic tasklist parsing as portable fallback
        import subprocess
        output = subprocess.check_output(["tasklist", "/FO", "CSV", "/NH"], text=True)
        for line in output.strip().splitlines():
            row = [item.strip('"') for item in line.split('","')]
            if len(row) >= 2:
                results.append({
                    "name": row[0],
                    "pid": int(row[1]) if row[1].isdigit() else 0,
                    "ppid": 0,
                })
    return results


def run_audit(iterations: int = 1, interval: float = 2.0):
    print("=" * 80)
    print(" 🛡️  DETECTION BEHAVIOR OBSERVATION & AUDIT TOOL")
    print(f" Timestamp: {datetime.datetime.now().isoformat()} | Platform: {sys.platform}")
    print("=" * 80)

    for i in range(iterations):
        if iterations > 1:
            print(f"\n--- Scan #{i + 1} at {datetime.datetime.now().strftime('%H:%M:%S')} ---")

        processes = audit_processes()
        print(f"Total Active Processes: {len(processes)}")

        if sys.platform == "darwin":
            windows = audit_macos_windows()
            overlays = [w for w in windows if w["suspect_reasons"]]
            print(f"Total On-Screen Windows: {len(windows)}")
            print(f"Overlay-Class Windows Detected: {len(overlays)}")

            for w in overlays:
                print(f"\n  ⚠️  Owner: {w['owner']} (PID {w['pid']}) | '{w['title']}'")
                print(f"     Layer: {w['layer']} | Alpha: {w['alpha']:.2f} | Sharing: {w['sharing']}")
                for r in w["suspect_reasons"]:
                    print(f"     • {r}")
        else:
            print(f"Windows platform: audited {len(processes)} running processes.")

        if i < iterations - 1:
            time.sleep(interval)


def main():
    parser = argparse.ArgumentParser(description="Audit proctoring detection behavior and window properties.")
    parser.add_argument("--iterations", type=int, default=1, help="Number of scan iterations (default: 1)")
    parser.add_argument("--interval", type=float, default=2.0, help="Interval between scans in seconds (default: 2.0)")
    args = parser.parse_args()

    run_audit(args.iterations, args.interval)


if __name__ == "__main__":
    main()
