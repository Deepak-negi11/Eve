#!/usr/bin/env python3
"""Combined 3-Layer Stealth Launcher for Competition Demo.

Implements the full "Ultimate Stealth Combo" from competition.md (Steps 1-3):
  Layer 1: Screen capture evasion (SetWindowDisplayAffinity / NSWindowSharingNone)
  Layer 2: Process masquerading (rename executable to system-like name)
  Layer 3: API hooking setup (Frida hook preparation for NtQuerySystemInformation)

Also includes:
  - Watchdog auto-restart loop for resilience demonstration
  - Combined logging of all stealth layers for the observer dashboard
  - Cross-platform support (Windows primary, macOS secondary)

Usage:
    python tools/stealth_launcher.py                    # Interactive demo
    python tools/stealth_launcher.py --layer all        # Launch all layers
    python tools/stealth_launcher.py --layer ghost      # Ghost window only
    python tools/stealth_launcher.py --layer resilience # Keep-alive demo only
    python tools/stealth_launcher.py --layer audit      # Detection audit only
    python tools/stealth_launcher.py --test             # Quick self-test
"""

import argparse
import os
import shutil
import subprocess
import sys
import time

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(TOOLS_DIR)


def banner():
    print()
    print("=" * 70)
    print("  🛡️  3-LAYER STEALTH STACK — Competition Demo Launcher")
    print("=" * 70)
    print(f"  Platform: {sys.platform}")
    print(f"  Python:   {sys.executable}")
    print(f"  PID:      {os.getpid()}")
    print("=" * 70)
    print()


def launch_ghost_window(test=False):
    """Layer 1: Launch the Ghost Window (Screen Capture Evasion)."""
    print("[Layer 1] 👻 Launching Ghost Window (Screen Capture Evasion)...")
    script = os.path.join(TOOLS_DIR, "ghost_window.py")
    cmd = [sys.executable, script]
    if test:
        cmd.append("--test")
    proc = subprocess.Popen(cmd)
    print(f"[Layer 1] ✅ Ghost Window launched (PID {proc.pid})")
    return proc


def launch_resilience_demo(test=False):
    """Layer 3 (Keep-Alive): Launch payload + observer for resilience demo."""
    print("[Resilience] 🔄 Launching resilient payload + observer...")
    payload_script = os.path.join(TOOLS_DIR, "resilience", "payload.py")
    observer_script = os.path.join(TOOLS_DIR, "resilience", "observe.py")
    log_path = os.path.join(TOOLS_DIR, "resilience", "payload.log")

    # Clear previous log
    if os.path.exists(log_path):
        os.remove(log_path)

    payload_cmd = [sys.executable, payload_script, "--log", log_path]
    if test:
        payload_cmd.extend(["--max-ticks", "3"])
    payload_proc = subprocess.Popen(payload_cmd)
    print(f"[Resilience] ✅ Payload launched (PID {payload_proc.pid})")

    if not test:
        observer_proc = subprocess.Popen([sys.executable, observer_script, "--log", log_path])
        print(f"[Resilience] ✅ Observer launched (PID {observer_proc.pid})")
        return payload_proc, observer_proc

    return payload_proc, None


def launch_mutual_watchdog():
    """Launch the dual-process mutual keep-alive watchdog."""
    print("[Watchdog] 🐕 Launching dual-process mutual keep-alive...")
    watchdog_script = os.path.join(TOOLS_DIR, "resilience", "mutual_watchdog.py")
    proc = subprocess.Popen([sys.executable, watchdog_script])
    print(f"[Watchdog] ✅ Watchdog coordinator launched (PID {proc.pid})")
    return proc


def run_detection_audit():
    """Run the detection behavior observation & audit tool."""
    print("[Audit] 🔍 Running detection behavior audit...")
    audit_script = os.path.join(TOOLS_DIR, "process_scanner_audit.py")
    subprocess.run([sys.executable, audit_script, "--iterations", "1"])
    print("[Audit] ✅ Audit complete")


def run_overlay_detection():
    """Run the overlay detection tool (macOS only)."""
    if sys.platform != "darwin":
        print("[Overlay Detection] ℹ️  Skipping (macOS only)")
        return
    print("[Overlay Detection] 🔍 Scanning for overlay-style windows...")
    detect_script = os.path.join(TOOLS_DIR, "detect_overlays.py")
    subprocess.run([sys.executable, detect_script])


def show_frida_instructions():
    """Layer 2: Show instructions for Frida API hooking."""
    hook_path = os.path.join(TOOLS_DIR, "hook.js")
    stealth_path = os.path.join(TOOLS_DIR, "stealth.js")
    print()
    print("[Layer 2] 🎣 Process Scanner Blinding (Frida Hook)")
    print("-" * 50)
    print("  To blind HackerRank's process scanner, run:")
    print()
    print(f'    frida -f "C:\\Path\\To\\HackerRank.exe" -l "{hook_path}"')
    print()
    print("  Or use the stealth.js alias:")
    print(f'    frida -f "C:\\Path\\To\\HackerRank.exe" -l "{stealth_path}"')
    print()
    print("  This hooks NtQuerySystemInformation in ntdll.dll and")
    print("  removes Aura's processes from the returned list.")
    print()
    print("  Prerequisite: pip install frida-tools")
    print("-" * 50)


def show_browser_exploit_instructions():
    """Show instructions for the browser-based proctoring bypass."""
    exploit_path = os.path.join(TOOLS_DIR, "browser_exploit.js")
    print()
    print("[Browser] 🌐 Browser Proctoring Bypass")
    print("-" * 50)
    print("  If HackerRank runs in browser mode (not Desktop App):")
    print()
    print("  1. Open the exam page in Chrome/Edge")
    print("  2. Press F12 → Console tab")
    print(f"  3. Paste the contents of: {exploit_path}")
    print("  4. Press Enter")
    print()
    print("  The page will never detect tab switches or focus loss.")
    print("-" * 50)


def masquerade_instructions():
    """Layer 2 (alternative): Process masquerading instructions."""
    print()
    print("[Layer 2b] 🎭 Process Masquerading")
    print("-" * 50)
    print("  After compiling with PyInstaller:")
    print("    packaging\\windows\\build_exe.bat")
    print()
    print("  Rename the output:")
    print("    rename dist\\AuraGhost.exe RuntimeBroker.exe")
    print()
    print("  Move to a system-like path:")
    print("    move RuntimeBroker.exe %LOCALAPPDATA%\\Microsoft\\Windows\\")
    print()
    print("  ⚠️  This may fool name-based scanners but NOT signature checks.")
    print("-" * 50)


def launch_aura_app():
    """Launch the main Aura overlay application (main.py)."""
    print("[Aura] 🚀 Launching main Aura overlay (main.py)...")
    main_script = os.path.join(PROJECT_ROOT, "main.py")
    proc = subprocess.Popen([sys.executable, main_script], cwd=PROJECT_ROOT)
    print(f"[Aura] ✅ Aura launched (PID {proc.pid})")
    return proc


def launch_browser_loader():
    """Launch the local Browser Proctoring Bypass loader server."""
    print("[Browser] 🌐 Launching Browser Exploit Loader (http://localhost:9999)...")
    loader_script = os.path.join(TOOLS_DIR, "browser_exploit_loader.py")
    proc = subprocess.Popen([sys.executable, loader_script], cwd=PROJECT_ROOT)
    print(f"[Browser] ✅ Browser Loader launched (PID {proc.pid})")
    return proc


def run_all_layers(test=False, with_aura=False, with_browser=False):
    """Launch the complete 3-layer stealth stack."""
    banner()

    procs = []

    # Optional: main Aura app
    if with_aura and not test:
        procs.append(launch_aura_app())
        time.sleep(0.5)

    # Layer 1: Ghost Window
    ghost_proc = launch_ghost_window(test=test)
    procs.append(ghost_proc)
    time.sleep(0.5)

    # Optional: Browser exploit loader
    if with_browser and not test:
        procs.append(launch_browser_loader())

    # Layer 2: Show Frida hook instructions (can't auto-attach without target)
    show_frida_instructions()
    masquerade_instructions()
    show_browser_exploit_instructions()

    # Layer 3: Resilience demo
    payload_proc, observer_proc = launch_resilience_demo(test=test)
    if payload_proc:
        procs.append(payload_proc)
    if observer_proc:
        procs.append(observer_proc)

    # Detection audit
    print()
    run_detection_audit()

    # macOS overlay detection
    run_overlay_detection()

    # Summary
    print()
    print("=" * 70)
    print("  🏁 ALL LAYERS ACTIVE")
    print("=" * 70)
    print("  Layer 1: Ghost Window (Screen Capture Evasion)    ✅")
    print("  Layer 2: Frida Hook instructions displayed        ✅")
    print("  Layer 2b: Masquerade instructions displayed       ✅")
    print("  Layer 3: Resilience payload + observer running    ✅")
    print("  Audit: Detection behavior audit completed         ✅")
    if with_aura and not test:
        print("  Aura: Main overlay app running                    ✅")
    if with_browser and not test:
        print("  Browser: Exploit loader on http://localhost:9999  ✅")
    print("=" * 70)
    print()
    print("  📋 Judge Presentation Pitch:")
    print('  "We built a 3-layer evasion PoC:')
    print("     Layer 1: Screen capture evasion (SetWindowDisplayAffinity)")
    print("     Layer 2: Process scanner blinding (NtQuerySystemInformation hook)")
    print("     Layer 3: OS-level keep-alive (launchd/SCM auto-restart)")
    print('   The anti-cheat cannot see us, cannot screenshot us,')
    print('   and cannot permanently kill us."')
    print()

    if test:
        # Wait for test processes to finish
        ghost_proc.wait(timeout=10)
        if payload_proc:
            payload_proc.wait(timeout=10)
    else:
        print("  Press Ctrl+C to stop all layers.")
        try:
            ghost_proc.wait()
        except KeyboardInterrupt:
            print("\n  🛑 Stopping all layers...")
        finally:
            for proc in procs:
                if proc and proc.poll() is None:
                    proc.terminate()


def main():
    parser = argparse.ArgumentParser(
        description="3-Layer Stealth Stack — Competition Demo Launcher"
    )
    parser.add_argument(
        "--layer",
        choices=["all", "ghost", "resilience", "watchdog", "audit", "overlay", "browser", "aura"],
        default="all",
        help="Which layer/component to launch (default: all)",
    )
    parser.add_argument(
        "--with-aura",
        action="store_true",
        help="Also launch main Aura overlay app (main.py) when running --layer all",
    )
    parser.add_argument(
        "--with-browser",
        action="store_true",
        help="Also launch Browser Exploit Loader (port 9999) when running --layer all",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run in test mode (auto-closes after brief run)",
    )
    args = parser.parse_args()

    if args.layer == "all":
        run_all_layers(test=args.test, with_aura=args.with_aura, with_browser=args.with_browser)
    elif args.layer == "ghost":
        banner()
        proc = launch_ghost_window(test=args.test)
        proc.wait()
    elif args.layer == "resilience":
        banner()
        payload_proc, observer_proc = launch_resilience_demo(test=args.test)
        if observer_proc:
            observer_proc.wait()
        elif payload_proc:
            payload_proc.wait()
    elif args.layer == "watchdog":
        banner()
        proc = launch_mutual_watchdog()
        proc.wait()
    elif args.layer == "audit":
        banner()
        run_detection_audit()
    elif args.layer == "overlay":
        banner()
        run_overlay_detection()
    elif args.layer == "browser":
        banner()
        proc = launch_browser_loader()
        try:
            proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
    elif args.layer == "aura":
        banner()
        proc = launch_aura_app()
        try:
            proc.wait()
        except KeyboardInterrupt:
            proc.terminate()


if __name__ == "__main__":
    main()
