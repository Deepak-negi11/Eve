#!/usr/bin/env python3
"""Start the Mac overlay from any folder and leave it running in the background."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aura_runtime import copy_application, source_project


PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from core.overlay_config import DEFAULT_OVERLAY_OPACITY
ENTRY = PROJECT / 'main.py'
PYTHON = PROJECT / 'venv' / 'bin' / 'python'
STATE = Path.home() / 'Library' / 'Application Support' / 'Aura'
LOG_DIR = Path.home() / 'Library' / 'Logs' / 'Aura'
PID_FILE = STATE / 'launcher.json'
LOG_FILE = LOG_DIR / 'aura.log'
RUNTIME = STATE / 'runtime'


def running_pid():
    try:
        saved = json.loads(PID_FILE.read_text())
        pid = saved['pid']
        source = source_project(PROJECT)
        entry = saved.get('entry', str(source / 'main.py'))
        allowed = {str(source / 'main.py'), str(RUNTIME / 'main.py')}
        if saved.get('project') != str(source) or entry not in allowed or not isinstance(pid, int) or pid <= 1:
            return None
        result = subprocess.run(['ps', '-p', str(pid), '-o', 'command='],
                                capture_output=True, text=True)
        # Do not trust a stale PID that macOS has reassigned to another process.
        if result.returncode == 0 and result.stdout.strip().endswith(entry):
            return pid
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def show_running(pid):
    """Show the existing overlay without taking a screenshot or starting a chat."""
    try:
        result = subprocess.run(['lsof', '-Pan', '-p', str(pid), '-iTCP', '-sTCP:LISTEN', '-Fn'],
                                capture_output=True, text=True, timeout=3)
        for line in result.stdout.splitlines():
            if not line.startswith('n127.0.0.1:'):
                continue
            port = line.rsplit(':', 1)[-1]
            if not port.isdigit():
                continue
            base = 'http://127.0.0.1:' + port
            with urlopen(base + '/api/overlay', timeout=2) as response:
                if json.load(response).get('process_id') != pid:
                    continue
            with urlopen(Request(base + '/api/overlay/reveal', method='POST'), timeout=5) as response:
                state = json.load(response)
                window = state.get('native_window') or {}
                return bool(state.get('success') and window.get('visible') and
                            abs(window.get('opacity', 0) - DEFAULT_OVERLAY_OPACITY) < .001)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return False


def main():
    parser = argparse.ArgumentParser(description='Open Aura in the background. Quit with Option+Shift+Q.')
    parser.parse_args()
    if sys.platform != 'darwin':
        parser.error('This launcher is for the Mac overlay.')
    if not PYTHON.is_file():
        parser.error('Aura needs its venv. Run: python3.11 -m venv venv && venv/bin/pip install -r requirements.txt in ' + str(PROJECT))
    STATE.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with (STATE / 'launcher.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        project = PROJECT
        if PROJECT != RUNTIME and (RUNTIME / 'aura-source.json').exists() and source_project(RUNTIME) == PROJECT:
            copy_application(PROJECT, RUNTIME)
            project = RUNTIME
        pid = running_pid()
        if pid:
            shown = show_running(pid)
            print('Aura is already running (PID {}). {}'.format(pid,
                  'Overlay revealed at 10% opacity.' if shown else 'Could not reveal the overlay; try Option+Z.'))
            return 0
        descriptor = os.open(str(LOG_FILE), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(descriptor, 'a') as log:
            # Keep the venv path: resolving its Python symlink loses the venv.
            process = subprocess.Popen([str(project / 'venv/bin/python'), '-u', str(project / 'main.py')], cwd=str(project),
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       start_new_session=True)
        PID_FILE.write_text(json.dumps({'pid': process.pid, 'project': str(source_project(PROJECT)), 'entry': str(project / 'main.py')}))
        time.sleep(0.3)
        if process.poll() is not None:
            print('Aura could not start. See {}'.format(LOG_FILE), file=sys.stderr)
            return 1
        print('Starting Aura in the background (PID {}).'.format(process.pid))
        print('Option+R: show and capture. Option+Shift+Q: quit.')
        print('Log: {}'.format(LOG_FILE))
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
