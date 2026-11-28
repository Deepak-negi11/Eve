"""Install only Aura's app files outside macOS-protected Documents folders."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

# Importable whether run as a script or imported by a sibling launcher.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.app_paths import bootstrap_state_files

APP_DIRECTORIES = ('api', 'core', 'services', 'web', 'scripts')
APP_FILES = ('main.py', 'window_manager.py', 'requirements.txt', 'overlay_config.json')


def copy_application(source, target, include_environment=False):
    source, target = Path(source), Path(target)
    target.mkdir(parents=True, exist_ok=True)
    for name in APP_DIRECTORIES:
        shutil.copytree(source / name, target / name, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for name in APP_FILES:
        shutil.copy2(source / name, target / name)
    if include_environment:
        # ditto merges repeated installs while preserving Python's venv symlinks.
        subprocess.run(['/usr/bin/ditto', str(source / 'venv'), str(target / 'venv')], check=True)
    # Local Codex uses its existing sign-in. Do not copy source .env/API secrets.
    bootstrap_state_files(target)
    (target / 'aura-source.json').write_text(json.dumps({'project': str(source)}))


def source_project(project):
    path = Path(project) / 'aura-source.json'
    if path.exists():
        return Path(json.loads(path.read_text())['project'])
    return Path(project)
