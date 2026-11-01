"""Launch-key behavior without synthesizing input or operating native windows."""

import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location('aura_test_' + name, ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StartupLauncherTests(unittest.TestCase):
    def test_installed_runtime_contains_every_top_level_app_module(self):
        module = load('aura_runtime')
        self.assertTrue({path.name for path in ROOT.glob('*.py')}.issubset(module.APP_FILES))

    def test_runtime_copy_preserves_app_config_without_copying_api_secrets(self):
        module = load('aura_runtime')
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / 'source', Path(directory) / 'runtime'
            source.mkdir()
            for name in module.APP_DIRECTORIES:
                (source / name).mkdir()
                (source / name / 'app.txt').write_text('application code')
            for name in module.APP_FILES:
                (source / name).write_text('application config')
            (source / '.env').write_text('SECRET=do-not-copy')
            (source / 'ai_providers.json').write_text('private-provider-keys')
            module.copy_application(source, target)
            self.assertEqual((target / 'overlay_config.json').read_text(), 'application config')
            self.assertNotIn('SECRET', (target / '.env').read_text())
            self.assertEqual((target / 'ai_providers.json').read_text(), '[]\n')
            self.assertEqual(module.source_project(target), source)
            module.copy_application(source, target)

    def test_repeat_and_release_never_start_duplicate_launch_workers(self):
        module = load('aura_hotkey')
        worker = Mock()
        worker.is_alive.return_value = False
        with patch.object(module.threading, 'Thread', return_value=worker), patch.object(module.time, 'monotonic', side_effect=[10, 10.1]):
            shortcut = module.StartupShortcut()
            shortcut.handle(None, 0, True)
            shortcut.handle(None, 0, False)
            shortcut.handle(None, 0, True)
        worker.start.assert_called_once()

    def test_launch_uses_existing_detached_launcher_and_project_venv(self):
        module = load('aura_hotkey')
        with tempfile.TemporaryDirectory() as directory, patch.object(module, 'LOG_DIR', Path(directory)), patch.object(module.subprocess, 'run') as run:
            module.StartupShortcut().launch()
        self.assertEqual(run.call_args.args[0], [str(ROOT / 'venv/bin/python'), str(ROOT / 'scripts/aura.py')])
        self.assertEqual(run.call_args.kwargs['cwd'], str(ROOT))
        self.assertIs(run.call_args.kwargs['stdin'], subprocess.DEVNULL)

    def test_existing_overlay_is_shown_without_capture_after_pid_verification(self):
        module = load('aura')
        opened = []
        def urlopen(request, **kwargs):
            opened.append(request if isinstance(request, str) else request.full_url)
            payload = {'process_id': 42} if isinstance(request, str) else {'success': True, 'native_window': {'visible': True, 'opacity': .1}}
            return io.BytesIO(json.dumps(payload).encode())
        with patch.object(module.subprocess, 'run', return_value=Mock(stdout='p42\nn127.0.0.1:8002\n')), patch.object(module, 'urlopen', side_effect=urlopen):
            self.assertTrue(module.show_running(42))
        self.assertEqual(opened, ['http://127.0.0.1:8002/api/overlay', 'http://127.0.0.1:8002/api/overlay/reveal'])

    def test_a_hidden_window_is_not_misreported_as_successfully_revealed(self):
        module = load('aura')
        replies = [io.BytesIO(b'{"process_id":42}'), io.BytesIO(b'{"success":true,"native_window":{"visible":false,"opacity":0.1}}')]
        with patch.object(module.subprocess, 'run', return_value=Mock(stdout='n127.0.0.1:8002\n')), patch.object(module, 'urlopen', side_effect=replies):
            self.assertFalse(module.show_running(42))

    def test_unrelated_server_is_never_sent_a_window_command(self):
        module = load('aura')
        response = io.BytesIO(b'{"process_id": 99}')
        with patch.object(module.subprocess, 'run', return_value=Mock(stdout='n127.0.0.1:8002\n')), patch.object(module, 'urlopen', return_value=response) as open_url:
            self.assertFalse(module.show_running(42))
        open_url.assert_called_once()

    def test_reassigned_pid_is_not_treated_as_aura(self):
        module = load('aura')
        with tempfile.TemporaryDirectory() as directory:
            pid_file = Path(directory) / 'launcher.json'
            pid_file.write_text(json.dumps({'pid': 42, 'project': str(ROOT)}))
            with patch.object(module, 'PID_FILE', pid_file), patch.object(module.subprocess, 'run', return_value=Mock(returncode=0, stdout='/unrelated/program')):
                self.assertIsNone(module.running_pid())
