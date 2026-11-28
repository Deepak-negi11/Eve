"""launchd Keep Running rules, with launchctl and the home folder faked."""

import os
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

from core import macos_agent


class FakeLaunchctl:
    def __init__(self):
        self.loaded = False
        self.calls = []

    def __call__(self, *args):
        self.calls.append(args)
        code = 0
        if args[0] == 'print':
            code = 0 if self.loaded else 113
        elif args[0] == 'bootstrap':
            self.loaded = True
        elif args[0] == 'bootout':
            self.loaded = False
        return type('Result', (), {'returncode': code, 'stderr': ''})()


class MacAgentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.launchctl = FakeLaunchctl()
        for patcher in (patch.object(Path, 'home', return_value=self.home),
                        patch.dict(os.environ, {'AURA_STATE_DIR': str(self.home / 'state')}),
                        patch.object(macos_agent, '_launchctl', self.launchctl),
                        patch.object(macos_agent, 'reveal_running', return_value=True)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.exe = '/Applications/Aura.app/Contents/MacOS/Aura'

    def commands(self):
        return [call[0] for call in self.launchctl.calls if call[0] != 'print']

    def test_agent_restarts_only_after_abnormal_exit_and_starts_at_login(self):
        config = macos_agent.agent_config(self.exe)
        self.assertEqual(config['KeepAlive'], {'SuccessfulExit': False})
        self.assertTrue(config['RunAtLoad'])
        self.assertEqual(config['ProgramArguments'], [self.exe, macos_agent.MANAGED_FLAG])
        self.assertTrue(macos_agent.is_managed_launch(['Aura', '--managed']))
        self.assertFalse(macos_agent.is_managed_launch(['Aura']))

    def test_first_finder_launch_installs_agent_and_hands_off(self):
        self.assertTrue(macos_agent.hand_off_to_launchd(self.exe))
        saved = plistlib.loads(macos_agent.agent_path().read_bytes())
        self.assertEqual(saved['Label'], macos_agent.LABEL)
        self.assertEqual(self.commands(), ['bootstrap', 'kickstart'])
        self.assertTrue(macos_agent.load_preferences()['keep_running_offered'])

    def test_later_launch_only_kickstarts_the_loaded_unchanged_agent(self):
        macos_agent.hand_off_to_launchd(self.exe)
        self.launchctl.calls.clear()
        self.assertTrue(macos_agent.hand_off_to_launchd(self.exe))
        self.assertEqual(self.commands(), ['kickstart'])

    def test_turning_keep_running_off_is_respected_on_next_open(self):
        macos_agent.hand_off_to_launchd(self.exe)
        macos_agent.disable()
        self.assertFalse(macos_agent.agent_path().exists())
        self.launchctl.calls.clear()
        self.assertFalse(macos_agent.hand_off_to_launchd(self.exe))
        self.assertEqual(self.commands(), [])

    def test_enable_from_unmanaged_copy_waits_for_it_to_exit(self):
        with patch.object(macos_agent.subprocess, 'Popen') as popen:
            macos_agent.enable_after_exit(self.exe, 4242)
        self.assertTrue(macos_agent.agent_path().exists())
        self.assertEqual(self.commands(), [])
        args = popen.call_args.args[0]
        self.assertEqual(args[:2], ['/bin/sh', '-c'])
        self.assertIn('kill -0', args[2])
        self.assertEqual(args[4], '4242')
        self.assertTrue(popen.call_args.kwargs['start_new_session'])

    def test_failed_bootstrap_runs_unmanaged_instead_of_exiting(self):
        def refuse(*args):
            if args[0] == 'print':
                return type('Result', (), {'returncode': 113, 'stderr': ''})()
            return type('Result', (), {'returncode': 5, 'stderr': 'denied'})()
        with patch.object(macos_agent, '_launchctl', refuse):
            self.assertFalse(macos_agent.hand_off_to_launchd(self.exe))


if __name__ == '__main__':
    unittest.main()
