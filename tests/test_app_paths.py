"""Source vs. /Applications/Aura.app paths, without touching the real home folder."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from core import app_paths

ROOT = Path(__file__).resolve().parents[1]


class AppPathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bundle = self.root / 'bundle'
        self.bundle.mkdir()
        (self.bundle / 'overlay_config.json').write_text(json.dumps({'codexModel': 'bundled'}))
        self.state = self.root / 'state'
        self.home = self.root / 'home'
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)

    def bundled(self):
        return patch.multiple(sys, frozen=True, _MEIPASS=str(self.bundle), create=True)

    def test_source_run_uses_project_files_and_changes_nothing(self):
        self.assertFalse(app_paths.is_bundled_app())
        self.assertEqual(app_paths.resource_dir(), ROOT)
        self.assertEqual(app_paths.overlay_config_path(), ROOT / 'overlay_config.json')
        self.assertFalse(app_paths.prepare_app_environment())

    def test_bundle_seeds_an_editable_config_once_and_keeps_user_edits(self):
        with self.bundled(), patch.dict(os.environ, {'AURA_STATE_DIR': str(self.state)}):
            path = app_paths.overlay_config_path()
            self.assertEqual(path, self.state / 'overlay_config.json')
            self.assertEqual(json.loads(path.read_text())['codexModel'], 'bundled')
            path.write_text(json.dumps({'codexModel': 'mine'}))
            app_paths.overlay_config_path()
            self.assertEqual(json.loads(path.read_text())['codexModel'], 'mine')

    def test_bundle_prepares_state_dir_path_and_log_without_secrets(self):
        stdout, stderr = sys.stdout, sys.stderr
        self.addCleanup(setattr, sys, 'stdout', stdout)
        self.addCleanup(setattr, sys, 'stderr', stderr)
        env = {'AURA_STATE_DIR': str(self.state), 'HOME': str(self.home), 'PATH': '/usr/bin:/bin'}
        with self.bundled(), patch.dict(os.environ, env):
            with patch.object(Path, 'home', return_value=self.home):
                self.assertTrue(app_paths.prepare_app_environment())
                print('hello log')
                log = sys.stdout
                sys.stdout, sys.stderr = stdout, stderr
                log.close()
                path_entries = os.environ['PATH'].split(os.pathsep)
        self.assertEqual(Path.cwd().resolve(), self.state.resolve())
        self.assertEqual((self.state / '.env').read_text(), app_paths.DEFAULT_ENV)
        self.assertEqual((self.state / 'ai_providers.json').read_text(), '[]\n')
        self.assertIn(str(self.home / '.local/bin'), path_entries)
        self.assertIn('/opt/homebrew/bin', path_entries)
        self.assertEqual(path_entries[-2:], ['/usr/bin', '/bin'])
        self.assertIn('hello log', (self.home / 'Library/Logs/Aura/aura.log').read_text())

    def test_large_log_is_rotated_on_launch(self):
        logs = self.home / 'Library/Logs/Aura'
        logs.mkdir(parents=True)
        (logs / 'aura.log').write_bytes(b'x' * (app_paths.LOG_LIMIT_BYTES + 1))
        stdout, stderr = sys.stdout, sys.stderr
        self.addCleanup(setattr, sys, 'stdout', stdout)
        self.addCleanup(setattr, sys, 'stderr', stderr)
        with self.bundled(), patch.dict(os.environ, {'AURA_STATE_DIR': str(self.state)}):
            with patch.object(Path, 'home', return_value=self.home):
                app_paths.prepare_app_environment()
                log = sys.stdout
                sys.stdout, sys.stderr = stdout, stderr
                log.close()
        self.assertTrue((logs / 'aura.log.old').exists())
        self.assertLess((logs / 'aura.log').stat().st_size, 100)


if __name__ == '__main__':
    unittest.main()
