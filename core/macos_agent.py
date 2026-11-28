"""Keep Aura.app running under launchd until the user quits it.

A per-user LaunchAgent starts Aura at login and, through
``KeepAlive = {SuccessfulExit: false}``, relaunches it only after an abnormal
exit (crash, kill, or error). Quit Aura / Option+Shift+Q exits with status 0,
which launchd treats as a deliberate stop. Opening Aura.app from Finder,
Spotlight, or Launchpad hands off to this managed instance instead of starting
a second, unmanaged copy.
"""

import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
from urllib.request import Request, urlopen

from core.app_paths import log_dir, state_dir

LABEL = 'local.aura.app'
MANAGED_FLAG = '--managed'
RESTART_DELAY_SECONDS = 10
PREFERENCES = 'app-preferences.json'
RUNNING_FILE = 'app.json'


def agent_path():
    return Path.home() / 'Library' / 'LaunchAgents' / (LABEL + '.plist')


def domain():
    return 'gui/' + str(os.getuid())


def service():
    return domain() + '/' + LABEL


def is_managed_launch(argv=None):
    return MANAGED_FLAG in (sys.argv if argv is None else argv)


def agent_config(executable):
    logs = log_dir() / 'launchd.log'
    return {
        'Label': LABEL,
        'ProgramArguments': [str(executable), MANAGED_FLAG],
        'RunAtLoad': True,
        'KeepAlive': {'SuccessfulExit': False},
        'ThrottleInterval': RESTART_DELAY_SECONDS,
        'ProcessType': 'Interactive',
        'LimitLoadToSessionType': 'Aqua',
        'AssociatedBundleIdentifiers': [LABEL],
        'StandardOutPath': str(logs),
        'StandardErrorPath': str(logs),
    }


def _launchctl(*args):
    return subprocess.run(['/bin/launchctl', *args], capture_output=True, text=True)


def is_enabled():
    return agent_path().exists()


def is_loaded():
    return _launchctl('print', service()).returncode == 0


def enable(executable):
    """Install the agent and make sure launchd is running Aura. Returns an error or None."""
    path = agent_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    log_dir().mkdir(parents=True, exist_ok=True)
    data = plistlib.dumps(agent_config(executable))
    changed = not path.exists() or path.read_bytes() != data
    if changed:
        path.write_bytes(data)
        if is_loaded():
            _launchctl('bootout', service())
    if not is_loaded():
        result = _launchctl('bootstrap', domain(), str(path))
        if result.returncode and not is_loaded():
            return result.stderr.strip() or 'launchctl bootstrap failed'
    # Starts the job if it is loaded but stopped (for example after Quit).
    _launchctl('kickstart', service())
    return None


def enable_after_exit(executable, pid):
    """Install the agent now but load it once ``pid`` exits, so two copies never
    compete for the same global shortcuts."""
    path = agent_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps(agent_config(executable)))
    script = ('while /bin/kill -0 "$1" 2>/dev/null; do /bin/sleep 0.2; done; '
              '/bin/launchctl bootstrap "$2" "$3" 2>/dev/null; /bin/launchctl kickstart "$4"')
    subprocess.Popen(['/bin/sh', '-c', script, 'aura-handoff', str(pid), domain(), str(path), service()],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def disable():
    """Remove the agent. When called from the managed app, launchd stops it."""
    agent_path().unlink(missing_ok=True)
    _launchctl('bootout', service())


def load_preferences():
    try:
        return json.loads((state_dir() / PREFERENCES).read_text())
    except (OSError, ValueError):
        return {}


def save_preferences(values):
    path = state_dir() / PREFERENCES
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values))


def mark_keep_running_choice():
    preferences = load_preferences()
    preferences['keep_running_offered'] = True
    save_preferences(preferences)


def record_running(port):
    path = state_dir() / RUNNING_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'pid': os.getpid(), 'port': port}))


def reveal_running(timeout=8.0):
    """Ask the managed instance to show its overlay (used by a Finder launch)."""
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            running = json.loads((state_dir() / RUNNING_FILE).read_text())
            os.kill(running['pid'], 0)
            base = 'http://127.0.0.1:' + str(int(running['port']))
            with urlopen(Request(base + '/api/overlay/reveal', method='POST'), timeout=3) as response:
                return bool(json.load(response).get('success'))
        except (OSError, ValueError, KeyError, TypeError):
            time.sleep(0.5)
    return False


def hand_off_to_launchd(executable):
    """Run from an unmanaged launch. True means launchd now owns Aura and this copy should exit."""
    preferences = load_preferences()
    if not is_enabled() and preferences.get('keep_running_offered'):
        return False  # The user turned Keep Running off; run as a normal app.
    error = enable(executable)
    if not preferences.get('keep_running_offered'):
        mark_keep_running_choice()
    if error:
        print(f'⚠️ Could not hand Aura to launchd, running unmanaged: {error}')
        return False
    reveal_running()
    return True
