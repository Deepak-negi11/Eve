#!/usr/bin/env python3
"""A single registered launch shortcut, independent of the Aura window."""

import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from core.app_paths import log_dir, state_dir
from core.keyboard_shortcuts import REVEAL_SHORTCUT as BINDING, REVEAL_SHORTCUT_LABEL as LABEL
PYTHON = PROJECT / 'venv/bin/python'
STATE = state_dir()
LOG_DIR = log_dir()


class StartupShortcut:
    def __init__(self):
        self.thread = None
        self.last_launch = None

    def handle(self, tokens, code, pressed):
        if not pressed or (self.thread and self.thread.is_alive()):
            return
        now = time.monotonic()
        if self.last_launch is not None and now - self.last_launch < 1:
            return
        self.last_launch = now
        self.thread = threading.Thread(target=self.launch, daemon=True, name='Aura launcher')
        self.thread.start()

    def launch(self):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with (LOG_DIR / 'keyboard.log').open('a') as log:
            try:
                subprocess.run([str(PYTHON), str(PROJECT / 'scripts/aura.py')], cwd=str(PROJECT),
                               stdin=subprocess.DEVNULL, stdout=log, stderr=log, timeout=20)
            except (OSError, subprocess.TimeoutExpired) as error:
                print('Could not launch Aura: {}'.format(error), file=log, flush=True)


def main():
    import AppKit
    from Quartz import CGPreflightScreenCaptureAccess
    from core.macos_hotkeys import CarbonHotKeys

    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / 'keyboard.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        # This helper has no window, Dock icon, or general key-event monitor.
        app = AppKit.NSApplication.sharedApplication()
        if not app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyProhibited):
            raise RuntimeError('Could not start the background shortcut helper')
        shortcut = StartupShortcut()
        registry = CarbonHotKeys([BINDING], shortcut.handle, required_bindings=[BINDING])
        ready = registry.install()
        state_file = STATE / 'keyboard.json'
        state_file.write_text(json.dumps({'pid': os.getpid(), 'ready': ready, 'shortcut': LABEL,
                                         'unavailable': registry.failures,
                                         'screen_recording_ready': bool(CGPreflightScreenCaptureAccess())}))
        if not ready:
            raise RuntimeError('The launch shortcut is already assigned or unavailable: ' + LABEL)
        print('Ready: {} starts or shows Aura.'.format(LABEL), flush=True)
        try:
            app.run()
        finally:
            registry.close()
            state_file.write_text(json.dumps({'pid': os.getpid(), 'ready': False, 'shortcut': LABEL}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
