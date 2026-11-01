"""Carbon shortcut registration with a fake C API; never sends native input."""
import unittest
from unittest.mock import Mock
from core.macos_hotkeys import CarbonHotKeys, SIGNATURE


class RegisteredHotkeyTests(unittest.TestCase):
    def registry(self, failure=None):
        api = Mock()
        api.GetEventDispatcherTarget.return_value = 100
        api.InstallEventHandler.side_effect = lambda target, callback, count, events, data, output: setattr(output._obj, 'value', 200) or 0
        def register(code, modifiers, identity, target, options, output):
            if code == failure: return -9878
            output._obj.value = identity.identifier + 1000
            return 0
        api.RegisterEventHotKey.side_effect = register
        api.UnregisterEventHotKey.return_value = 0
        api.RemoveEventHandler.return_value = 0
        dispatch = Mock()
        registry = CarbonHotKeys(['<alt>+s', '<alt>+<shift>+q', '<alt>+<up>'], dispatch, api=api)
        return registry, api, dispatch

    def test_registers_only_requested_physical_chords_with_exclusive_ownership(self):
        registry, api, _ = self.registry()
        self.assertTrue(registry.install())
        calls = api.RegisterEventHotKey.call_args_list
        self.assertEqual([(call.args[0], call.args[1], call.args[4]) for call in calls],
                         [(1, 1 << 11, 1), (12, (1 << 11) | (1 << 9), 1), (126, 1 << 11, 1)])
        self.assertFalse(registry.failures)
        registry.close()
        self.assertEqual(api.UnregisterEventHotKey.call_count, 3)
        api.RemoveEventHandler.assert_called_once()

    def test_pressed_repeat_and_release_dispatch_once_each(self):
        registry, api, dispatch = self.registry()
        self.assertTrue(registry.install())
        def parameter(event, name, kind, actual, size, actual_size, output):
            output._obj.signature, output._obj.identifier = SIGNATURE, 1
            return 0
        api.GetEventParameter.side_effect = parameter
        api.GetEventKind.return_value = 5
        registry._event(None, 1, None)
        registry._event(None, 1, None)
        self.assertEqual(dispatch.call_count, 1)
        api.GetEventKind.return_value = 6
        registry._event(None, 1, None)
        self.assertEqual([call.args[2] for call in dispatch.call_args_list], [True, False])
        registry.close()

    def test_quit_registration_failure_does_not_claim_the_overlay_is_controllable(self):
        registry, api, _ = self.registry(failure=12)
        self.assertFalse(registry.install())
        self.assertIn('<alt>+<shift>+q', registry.failures)
        self.assertFalse(registry.references)
        api.RemoveEventHandler.assert_called_once()

    def test_noncritical_conflicts_are_reported(self):
        registry, _, _ = self.registry(failure=126)
        self.assertTrue(registry.install())
        self.assertEqual(registry.failures, ['<alt>+<up>'])
        registry.close()

    def test_startup_helper_registers_its_own_required_chord_without_owning_quit(self):
        original, api, dispatch = self.registry()
        chord = '<ctrl>+<alt>+<cmd>+a'
        registry = CarbonHotKeys([chord], dispatch, api=api, required_bindings=[chord])
        self.assertTrue(registry.install())
        call = api.RegisterEventHotKey.call_args
        self.assertEqual(call.args[0], 0)
        self.assertEqual(call.args[1], (1 << 12) | (1 << 11) | (1 << 8))
        self.assertEqual(len(registry.chords), 1)
        registry.close()

    def test_startup_helper_reports_registration_conflict_instead_of_claiming_readiness(self):
        _, api, dispatch = self.registry(failure=0)
        chord = '<ctrl>+<alt>+<cmd>+a'
        registry = CarbonHotKeys([chord], dispatch, api=api, required_bindings=[chord])
        self.assertFalse(registry.install())
        self.assertEqual(registry.failures, [chord])
