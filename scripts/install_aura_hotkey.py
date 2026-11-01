#!/usr/bin/env python3
"""Install/remove the per-user Aura launch shortcut at login."""

import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

from aura_runtime import copy_application

PROJECT = Path(__file__).resolve().parents[1]
LABEL = 'local.aura.keyboard'
AGENT = Path.home() / 'Library/LaunchAgents' / (LABEL + '.plist')
HELPER = PROJECT / 'scripts/aura_hotkey.py'
PYTHON = PROJECT / 'venv/bin/python'
LOG_DIR = Path.home() / 'Library/Logs/Aura'
RUNTIME = Path.home() / 'Library/Application Support/Aura/runtime'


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
            status_file.write_text(json.dumps({'ready': False, 'shortcut': 'Control+Option+Command+A'}))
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
    print('Installed Control+Option+Command+A. The shortcut also starts at login.')


if __name__ == '__main__':
    main()
