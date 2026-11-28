#!/usr/bin/env python3
"""Install/remove the per-user Aura launch shortcut at login."""

import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / 'scripts'))
from aura_runtime import copy_application
from core.app_paths import log_dir, state_dir
from core.keyboard_shortcuts import REVEAL_SHORTCUT_LABEL

LABEL = 'local.aura.keyboard'
AGENT = Path.home() / 'Library/LaunchAgents' / (LABEL + '.plist')
HELPER = PROJECT / 'scripts/aura_hotkey.py'
PYTHON = PROJECT / 'venv/bin/python'
LOG_DIR = log_dir()
RUNTIME = state_dir() / 'runtime'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uninstall', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'darwin':
        parser.error('This shortcut requires macOS.')
    domain = 'gui/' + str(os.getuid())
    if AGENT.exists():
        saved = plistlib.loads(AGENT.read_bytes())
        if not {str(HELPER), str(RUNTIME / 'scripts/aura_hotkey.py')}.intersection(saved.get('ProgramArguments', [])):
            parser.error('An unrelated launch agent already uses this name; left it untouched.')
        subprocess.run(['launchctl', 'bootout', domain + '/' + LABEL], capture_output=True)
    if args.uninstall:
        AGENT.unlink(missing_ok=True)
        status_file = RUNTIME.parent / 'keyboard.json'
        if status_file.exists():
            status_file.write_text(json.dumps({'ready': False, 'shortcut': REVEAL_SHORTCUT_LABEL}))
        print('Removed the Aura launch shortcut. The aura Terminal command still works.')
        return
    if not PYTHON.is_file():
        parser.error('Create this project\'s venv and install requirements first.')
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if PROJECT != RUNTIME:
        copy_application(PROJECT, RUNTIME, include_environment=True)
    config = {'Label': LABEL, 'ProgramArguments': [str(RUNTIME / 'venv/bin/python'), '-u', str(RUNTIME / 'scripts/aura_hotkey.py')],
              'WorkingDirectory': str(RUNTIME), 'RunAtLoad': True, 'KeepAlive': True,
              'ThrottleInterval': 10, 'ProcessType': 'Interactive',
              'StandardOutPath': str(LOG_DIR / 'keyboard.log'),
              'StandardErrorPath': str(LOG_DIR / 'keyboard.log')}
    AGENT.write_bytes(plistlib.dumps(config))
    result = subprocess.run(['launchctl', 'bootstrap', domain, str(AGENT)], capture_output=True, text=True)
    if result.returncode:
        parser.error('Could not start Aura\'s shortcut helper: ' + result.stderr.strip())
    print('Installed {}. The shortcut also starts at login.'.format(REVEAL_SHORTCUT_LABEL))


if __name__ == '__main__':
    main()
