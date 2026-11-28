"""Where Aura reads its bundled files and keeps per-user state.

Run from source, everything lives in the project folder. Run as
/Applications/Aura.app (a PyInstaller bundle, ``sys.frozen``), the bundle is
read-only: code and web assets come from the bundle, while settings, the saved
Codex chat, and logs live in the standard per-user macOS locations.
"""

import os
from pathlib import Path
import shutil
import sys

LOG_LIMIT_BYTES = 5 * 1024 * 1024
DEFAULT_ENV = 'DEV_MODE=False\nLOG_LEVEL=WARNING\n'
# Codex-only app: no API keys are seeded, so providers start empty.
DEFAULT_PROVIDERS = '[]\n'
# Finder and login launches get a minimal PATH; Codex may live in these.
EXTRA_PATH = ('~/.local/bin', '/opt/homebrew/bin', '/usr/local/bin')


def is_bundled_app():
    return bool(getattr(sys, 'frozen', False))


def resource_dir():
    if is_bundled_app():
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[1]


def state_dir():
    override = os.environ.get('AURA_STATE_DIR')
    return Path(override) if override else Path.home() / 'Library' / 'Application Support' / 'Aura'


def log_dir():
    return Path.home() / 'Library' / 'Logs' / 'Aura'


def log_file():
    return log_dir() / 'aura.log'


def overlay_config_path():
    """The app keeps an editable copy in Application Support; source uses the repo file."""
    bundled = resource_dir() / 'overlay_config.json'
    if not is_bundled_app():
        return bundled
    user = state_dir() / 'overlay_config.json'
    if not user.exists():
        user.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bundled, user)
    return user


def bootstrap_state_files(target):
    """Seed a writable app directory with the Codex-only defaults, once.

    Writes the ``.env`` and ``ai_providers.json`` Aura needs to start, never
    overwriting a user's existing files and never copying API keys from source.
    Shared by the bundled app and the from-source launcher so both agree.
    """
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    env = target / '.env'
    if not env.exists():
        env.write_text(DEFAULT_ENV)
    providers = target / 'ai_providers.json'
    if not providers.exists():
        providers.write_text(DEFAULT_PROVIDERS)


def prepare_app_environment():
    """Set up a Finder-launched bundle before any module reads .env or cwd files."""
    if not is_bundled_app():
        return False
    state = state_dir()
    state.mkdir(parents=True, exist_ok=True)
    os.chdir(state)
    bootstrap_state_files(state)
    overlay_config_path()

    path = os.environ.get('PATH', '/usr/bin:/bin:/usr/sbin:/sbin').split(os.pathsep)
    extra = [os.path.expanduser(item) for item in EXTRA_PATH]
    os.environ['PATH'] = os.pathsep.join([item for item in extra if item not in path] + path)

    logs = log_dir()
    logs.mkdir(parents=True, exist_ok=True)
    target = log_file()
    if target.exists() and target.stat().st_size > LOG_LIMIT_BYTES:
        target.replace(target.with_suffix('.log.old'))
    stream = open(target, 'a', buffering=1, encoding='utf-8', errors='replace')
    sys.stdout = sys.stderr = stream
    return True
