"""Exercise the real monitor class without importing main.py's GUI startup."""
import ast
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock


class GlobalCommandDeliveryTests(unittest.TestCase):
    def test_rapid_capture_presses_and_analyze_are_not_debounced_or_awaited(self):
        source = ast.parse((Path(__file__).resolve().parents[1] / 'main.py').read_text())
        definition = next(node for node in source.body if isinstance(node, ast.ClassDef) and node.name == 'GlobalCommandMonitor')
        namespace = {'os': os, 'tempfile': tempfile, 'time': time}
        exec(compile(ast.Module(body=[definition], type_ignores=[]), '<Aura command monitor>', 'exec'), namespace)
        monitor = namespace['GlobalCommandMonitor']()
        monitor._execute_browser_command = Mock()
        commands = ['capture_screenshot'] * 4 + ['process_screenshots']
        for index, command in enumerate(commands):
            self.assertTrue(monitor._process_command({'source': 'global_hotkey', 'command': command, 'command_id': str(index)}))
        self.assertEqual(monitor._execute_browser_command.call_count, 5)
        sent = [call.args[0] for call in monitor._execute_browser_command.call_args_list]
        self.assertTrue(all('captureScreenshot' in script for script in sent[:4]))
        self.assertIn('processScreenshots', sent[4])
