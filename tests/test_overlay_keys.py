"""Audit all twenty-one supported Mac chords without sending OS input."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock
import test_macos_keyboard_integration as helpers
from core.keyboard_shortcuts import MAC_KEY_CODES, ShortcutDispatcher


class OverlayKeyAuditTests(unittest.TestCase):
    def manager(self, combo):
        helper = helpers.MacKeyboardIntegrationTests()
        self.addCleanup(helper.doCleanups)
        inverse = {value: code for code, value in MAC_KEY_CODES.items()}
        events = [('on_press', SimpleNamespace(name='alt'))]
        for modifier in ('shift', 'ctrl', 'cmd'):
            if modifier + '+' in combo:
                events.append(('on_press', SimpleNamespace(name=modifier)))
        token = combo.split('+')[-1]
        key = SimpleNamespace(name=token) if token in ('up','down','left','right','esc') else SimpleNamespace(name=None, vk=inverse[token], char=None)
        events += [('on_press', key), ('on_press', key), ('on_release', key), ('on_release', SimpleNamespace(name='alt'))]
        _, manager, keyboard = helper.load_manager(events=events)
        manager.mac_controls = Mock()
        manager.overlay_enabled = True
        manager.current_transparency = .5
        manager._start_hotkey_listener_thread()
        return manager, keyboard

    def test_every_supported_chord_dispatches_exactly_one_expected_action(self):
        cases = {
            'alt+r': ('command', 'capture_screenshot'), 'alt+s': ('command', 'capture_screenshot'),
            'alt+p': ('command', 'process_screenshots'), 'alt+shift+r': ('command', 'reset_screenshot_queue'),
            'alt+n': ('command', 'new_chat'), 'alt+o': ('command', 'reset_interview'),
            'alt+1': ('level', 'transparent'), 'alt+2': ('level', 'semi'), 'alt+3': ('level', 'opaque'),
            'alt+z': ('hide', None), 'alt+esc': ('hide', None), 'alt+shift+q': ('quit', None),
            'alt+left': ('move', (-20, 0)), 'alt+right': ('move', (20, 0)),
            'alt+i': ('move', (0, -20)), 'alt+j': ('move', (0, 20)),
            'alt+up': ('scroll', None), 'alt+down': ('scroll', None),
            'alt+[': ('opacity', .4), 'alt+]': ('opacity', .6),
            'ctrl+cmd+alt+a': ('reveal', None),
        }
        for combo, (kind, expected) in cases.items():
            with self.subTest(combo=combo):
                manager, keyboard = self.manager(combo)
                bindings = keyboard.Listener.call_args.kwargs['bindings']
                self.assertEqual(len(bindings), 21)
                for unavailable in ('x','v','q','w','e','t','m','u'):
                    self.assertNotIn(f'<alt>+{unavailable}', bindings)
                commands = []
                while not manager.pending_commands.empty():
                    commands.append(manager.pending_commands.get_nowait())
                if kind in ('command', 'level'):
                    self.assertEqual(len(commands), 1)
                    self.assertEqual(commands[0]['command'] if kind == 'command' else commands[0]['level'], expected)
                else:
                    self.assertFalse(commands)
                if kind == 'hide': manager.mac_controls.toggle_visibility.assert_called_once()
                if kind == 'reveal': manager.mac_controls.reveal.assert_called_once()
                if kind == 'quit': manager.window.destroy.assert_called_once()
                if kind == 'move': manager.mac_controls.move.assert_called_once_with(*expected)
                if kind == 'scroll': manager._start_continuous_scrolling.assert_called_once()
                if kind == 'opacity':
                    manager.mac_controls.set_transparency.assert_called_once()
                    self.assertAlmostEqual(manager.current_transparency, expected)
                if combo == 'alt+r': manager.mac_controls.summon.assert_called_once()

    def test_rapid_native_commands_are_preserved_in_fifo_order(self):
        helper = helpers.MacKeyboardIntegrationTests()
        self.addCleanup(helper.doCleanups)
        _, manager, _ = helper.load_manager()
        for command in ['capture_screenshot'] * 4 + ['process_screenshots']:
            manager._write_command_file({'command': command, 'source': 'global_hotkey'})
        queued = []
        while not manager.pending_commands.empty():
            queued.append(manager.pending_commands.get_nowait())
        self.assertEqual([item['command'] for item in queued], ['capture_screenshot'] * 4 + ['process_screenshots'])
        self.assertEqual(len({item['command_id'] for item in queued}), 5)

    def test_all_registered_chords_dispatch_without_accessibility_and_quit_closes_window(self):
        helper = helpers.MacKeyboardIntegrationTests()
        self.addCleanup(helper.doCleanups)
        _, manager, keyboard = helper.load_manager()
        manager.mac_controls = Mock()
        manager.overlay_enabled = True
        manager._start_hotkey_listener_thread()
        bindings = keyboard.Listener.call_args.kwargs['bindings']
        callbacks = {chord: Mock(wraps=callback) for chord, callback in bindings.items()}
        dispatcher = ShortcutDispatcher(callbacks, is_macos=True)
        module, _, queued = helper.load_macos_window(trusted=False)
        module.CarbonHotKeys.return_value.install.return_value = True
        code_by_key = {value: code for code, value in MAC_KEY_CODES.items()} | {
            'left': 123, 'right': 124, 'down': 125, 'up': 126}
        with module.MacKeyListener(dispatcher.press, dispatcher.release, bindings) as listener:
            for callback, args in list(queued):
                callback(*args)
            listener.wait()
            self.assertTrue(listener.IS_TRUSTED)
            self.assertEqual(listener.backend, 'registered-hotkeys')
            module.Quartz.CGEventTapCreate.assert_not_called()
            for chord in bindings:
                tokens = frozenset(part.strip('<>') for part in chord.split('+'))
                key = next(iter(tokens - {'alt', 'shift', 'ctrl', 'cmd'}))
                listener._registered_event(tokens, code_by_key[key], True)
                listener._registered_event(tokens, code_by_key[key], False)
            listener.stop()
            listener.join()
        self.assertEqual(len(callbacks), 21)
        for callback in callbacks.values():
            callback.assert_called_once()
        self.assertFalse(dispatcher.pressed)
        manager.window.destroy.assert_called_once()

    def test_opacity_adjustments_stop_at_five_and_one_hundred_percent(self):
        for chord, start, expected in [('alt+[', .05, .05), ('alt+[', .1, .05), ('alt+]', 1., 1.)]:
            manager, keyboard = self.manager(chord)
            manager.current_transparency = start
            bindings = keyboard.Listener.call_args.kwargs['bindings']
            bindings['<alt>+' + chord.split('+')[-1]]()
            self.assertEqual(manager.current_transparency, expected)
            self.assertEqual(manager.mac_controls.set_transparency.call_args.args, (expected,))
