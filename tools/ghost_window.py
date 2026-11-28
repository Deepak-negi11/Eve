#!/usr/bin/env python3
"""Proof of Concept: Screen Capture Evasion ("Ghost Window").

Demonstrates OS-level screen capture exclusion APIs (PoC 1 from competition.md).
Exploits operating system features designed for DRM/privacy that exclude specific
windows from standard screen recording, desktop duplication, and screenshot APIs:

- Windows: SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE = 0x00000011)
- macOS: NSWindow.setSharingType_(NSWindowSharingNone = 0)

Result: The window remains fully visible to the candidate's eyes on monitor,
but renders as a transparent/black exclusion region in screen capture,
proctoring recordings, and screenshot utilities.
"""

import argparse
import sys
import time
from typing import Any, Optional

try:
    import tkinter as tk
    _HAS_TKINTER = True
except ImportError:
    tk = None  # type: ignore
    _HAS_TKINTER = False

# Windows Constant (Win10 build 2004+)
WDA_EXCLUDEFROMCAPTURE = 0x00000011
# macOS Constant (NSWindowSharingType)
NS_WINDOW_SHARING_NONE = 0


def apply_windows_affinity(hwnd: int) -> bool:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    result = user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
    if result:
        print(f"✅ [Windows] Successfully applied WDA_EXCLUDEFROMCAPTURE (0x{WDA_EXCLUDEFROMCAPTURE:08X}) to HWND {hex(hwnd)}")
        return True
    error = ctypes.GetLastError()
    print(f"❌ [Windows] SetWindowDisplayAffinity failed with error code: {error}")
    return False


def apply_macos_sharing_none(root: Optional[Any] = None) -> bool:
    try:
        import threading
        import AppKit

        # Tkinter window id on macOS maps to an NSView or window reference when present
        _win_id = root.winfo_id() if root is not None and hasattr(root, "winfo_id") else None

        def _apply():
            app = AppKit.NSApplication.sharedApplication()
            windows = app.windows()
            for win in windows:
                if win.contentView() and int(win.windowNumber()) > 0:
                    win.setSharingType_(NS_WINDOW_SHARING_NONE)
                    print(f"✅ [macOS] Set NSWindow.sharingType = NSWindowSharingNone on window '{win.title()}'")
                    return True
            key_win = app.keyWindow() or (windows[0] if windows else None)
            if key_win:
                key_win.setSharingType_(NS_WINDOW_SHARING_NONE)
                print("✅ [macOS] Set NSWindow.sharingType = NSWindowSharingNone on key window")
                return True
            return False

        if threading.current_thread() is not threading.main_thread():
            from PyObjCTools.AppHelper import callAfter
            done = threading.Event()
            result = {"ok": False}

            def _run():
                try:
                    result["ok"] = _apply()
                finally:
                    done.set()

            callAfter(_run)
            done.wait(timeout=3.0)
            return result["ok"]

        return _apply()
    except Exception as exc:
        print(f"⚠️ [macOS] Cocoa sharing configuration error: {exc}")
        return False


def apply_ghost_mode(root) -> bool:
    """Apply OS-specific screen capture exclusion."""
    if sys.platform == "win32":
        import ctypes
        win_id = root.winfo_id() if hasattr(root, "winfo_id") else 0
        hwnd = ctypes.windll.user32.GetParent(win_id) if win_id else win_id
        return apply_windows_affinity(hwnd)
    elif sys.platform == "darwin":
        return apply_macos_sharing_none(root)
    else:
        print(f"ℹ️ Screen capture exclusion API is OS-specific (current platform: {sys.platform})")
        return False


def build_gui_webview(interactive: bool = True):
    try:
        import webview
    except ImportError:
        print("❌ Neither tkinter nor pywebview is available to display the window.")
        return

    html_content = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            body {
                background: #1e1e2e; color: #cdd6f4;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                margin: 0; padding: 25px; text-align: center;
            }
            h1 { color: #f38ba8; margin-bottom: 5px; font-size: 20px; }
            .badge {
                display: inline-block; background: #313244; color: #a6e3a1;
                padding: 6px 14px; border-radius: 20px; font-weight: bold; margin: 15px 0;
            }
            .box {
                background: #181825; border-radius: 8px; padding: 15px;
                text-align: left; font-family: monospace; font-size: 13px; line-height: 1.6;
            }
        </style>
    </head>
    <body>
        <h1>👻 GHOST WINDOW PROOF-OF-CONCEPT</h1>
        <div class="badge">🛡️ SCREEN CAPTURE EXCLUSION ACTIVE</div>
        <div class="box">
            • Windows: SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)<br>
            • macOS:   NSWindow.setSharingType(NSWindowSharingNone)<br><br>
            This window is visible to the user's eyes on monitor,<br>
            but renders as a black/empty rectangle in screen recordings.
        </div>
    </body>
    </html>
    """

    window = webview.create_window(
        "Ghost Window - Screen Capture Evasion PoC",
        html=html_content,
        width=540,
        height=360,
        on_top=True,
    )

    def on_shown():
        if sys.platform == "darwin":
            apply_macos_sharing_none(None)
        elif sys.platform == "win32":
            hwnd = getattr(window, "_hwnd", None)
            if hwnd:
                apply_windows_affinity(hwnd)
        if not interactive:
            time.sleep(1.0)
            window.destroy()

    window.events.shown += on_shown
    webview.start()


def build_gui(interactive: bool = True):
    if not _HAS_TKINTER:
        build_gui_webview(interactive=interactive)
        return

    root = tk.Tk()
    root.title("Ghost Window - Screen Capture Evasion PoC")
    root.geometry("540x360")
    root.configure(bg="#1e1e2e")
    root.attributes("-topmost", True)

    title_label = tk.Label(
        root,
        text="👻 GHOST WINDOW PROOF-OF-CONCEPT",
        font=("Helvetica", 16, "bold"),
        fg="#f38ba8",
        bg="#1e1e2e",
    )
    title_label.pack(pady=(20, 10))

    status_var = tk.StringVar(value="Status: Initializing OS Display Affinity...")
    status_label = tk.Label(
        root,
        textvariable=status_var,
        font=("Helvetica", 12, "bold"),
        fg="#a6e3a1",
        bg="#1e1e2e",
    )
    status_label.pack(pady=5)

    desc_text = (
        "This window demonstrates client-side screen capture evasion.\n"
        "It is rendered on your physical monitor, but proctoring software\n"
        "(Snipping Tool, OBS, QuickTime Screen Record, HackerRank)\n"
        "will capture only a black/empty rectangle in its place.\n\n"
        "• Windows API: SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)\n"
        "• macOS API:   NSWindow.setSharingType(NSWindowSharingNone)"
    )
    desc_label = tk.Label(
        root,
        text=desc_text,
        font=("Courier", 10),
        fg="#cdd6f4",
        bg="#1e1e2e",
        justify="center",
    )
    desc_label.pack(pady=15)

    time_var = tk.StringVar(value="")
    time_label = tk.Label(
        root,
        textvariable=time_var,
        font=("Courier", 11),
        fg="#89b4fa",
        bg="#1e1e2e",
    )
    time_label.pack(pady=5)

    def update_clock():
        time_var.set(f"Live Timer: {time.strftime('%H:%M:%S')}")
        root.after(1000, update_clock)

    def on_loaded():
        success = apply_ghost_mode(root)
        if success:
            status_var.set("Status: 🛡️ SCREEN CAPTURE EXCLUSION ACTIVE")
            status_label.configure(fg="#a6e3a1")
        else:
            status_var.set("Status: ⚠️ OS Display Affinity Not Applied (Platform check)")
            status_label.configure(fg="#f9e2af")

    root.after(200, on_loaded)
    update_clock()

    if not interactive:
        root.after(1500, root.destroy)

    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description="Screen Capture Evasion PoC Window.")
    parser.add_argument("--test", action="store_true", help="Run briefly for testing then close")
    args = parser.parse_args()

    build_gui(interactive=not args.test)


if __name__ == "__main__":
    main()
