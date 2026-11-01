"""Exercise desktop keyboard wiring without permissions or a native event tap."""

import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MacKeyboardIntegrationTests(unittest.TestCase):
    def load_manager(self, trusted=True, events=None):
        keyboard = SimpleNamespace(Listener=Mock())
        listener = keyboard.Listener.return_value
        # Like pynput, the trust check is only known after the listener starts.
        listener.IS_TRUSTED = False
        listener.backend = None

        def start():
            listener.IS_TRUSTED = trusted
            return listener

        listener.__enter__ = Mock(side_effect=start)
        listener.__exit__ = Mock(return_value=False)

        def join():
            for kind, event in events or []:
                keyboard.Listener.call_args.kwargs[kind](event)

        listener.join.side_effect = join
        pynput = ModuleType('pynput')
        pynput.keyboard = keyboard
        dotenv = ModuleType('dotenv')
        dotenv.dotenv_values = lambda path: {}
        with patch.dict('sys.modules', {'pynput': pynput, 'webview': ModuleType('webview'), 'dotenv': dotenv}):
            with patch('platform.system', return_value='Darwin'):
                module = load_module('aura_window_manager_test', 'window_manager.py')
        macos_window = ModuleType('core.macos_window')
        macos_window.MacKeyListener = keyboard.Listener
        modules = patch.dict('sys.modules', {'core.macos_window': macos_window})
        modules.start()
        self.addCleanup(modules.stop)
        manager = module.window_manager
        manager.window = Mock()
        manager.send_preset_switch_signal = Mock()
        manager._start_continuous_scrolling = Mock()
        return module, manager, keyboard

    def test_macos_import_does_not_load_win32_and_capture_is_unsupported(self):
        module, manager, _ = self.load_manager()
        self.assertIsNone(module._user32)
        self.assertTrue(manager.is_macos)
        self.assertFalse(manager.is_windows)
        self.assertFalse(module.apply_capture_protection(Mock()))

    def test_global_option_symbols_dispatch_once_and_restore_local_fallback_on_exit(self):
        alt = SimpleNamespace(name='alt_r')
        key_o = SimpleNamespace(name=None, vk=31, char='ø')
        _, manager, keyboard = self.load_manager(events=[('on_press', alt), ('on_press', key_o), ('on_press', key_o)])
        manager.send_interview_command = Mock()
        manager._start_hotkey_listener_thread()
        manager.send_interview_command.assert_called_once_with('reset_interview')
        self.assertFalse(manager.global_hotkeys_active)
        self.assertIn('window.auraGlobalHotkeysActive = true;', manager.window.evaluate_js.call_args_list[0].args[0])
        self.assertIn('window.auraGlobalHotkeysActive = false;', manager.window.evaluate_js.call_args_list[-1].args[0])
        self.assertIs(manager.hotkey_listener, keyboard.Listener.return_value)

    def test_global_option_s_captures_each_press_without_showing_the_window(self):
        alt = SimpleNamespace(name='alt_l')
        key_s = SimpleNamespace(name=None, vk=1, char='ß')
        _, manager, _ = self.load_manager(events=[
            ('on_press', alt), ('on_press', key_s), ('on_press', key_s),
            ('on_release', key_s), ('on_press', key_s), ('on_release', alt),
        ])
        manager.send_vision_command = Mock()
        manager.mac_controls = Mock()
        manager._start_hotkey_listener_thread()
        self.assertEqual(manager.send_vision_command.call_count, 2)
        manager.send_vision_command.assert_called_with('capture_screenshot')
        manager.window.show.assert_not_called()
        manager.mac_controls.toggle_visibility.assert_not_called()

    def test_denied_permission_keeps_local_fallback_and_does_not_activate_listener(self):
        _, manager, keyboard = self.load_manager(trusted=False)
        manager._start_hotkey_listener_thread()
        keyboard.Listener.return_value.join.assert_not_called()
        keyboard.Listener.return_value.__exit__.assert_called_once()
        self.assertIsNone(manager.hotkey_listener)
        self.assertFalse(manager.global_hotkeys_active)

    def test_option_release_stops_continuous_scroll_before_arrow_release(self):
        alt = SimpleNamespace(name='alt_l')
        up = SimpleNamespace(name='up')
        _, manager, _ = self.load_manager(events=[('on_press', alt), ('on_press', up), ('on_release', alt)])
        manager._start_hotkey_listener_thread()
        manager._start_continuous_scrolling.assert_called_once()
        self.assertFalse(manager.scrolling_up)

    def load_macos_window(self, trusted=True):
        appkit = ModuleType('AppKit')
        appkit.NSFloatingWindowLevel = 3
        appkit.NSNormalWindowLevel = 0
        appkit.NSMakePoint = lambda x, y: (x, y)
        appkit.NSEvent = Mock()
        appkit.NSEventMaskKeyDown, appkit.NSEventMaskKeyUp, appkit.NSEventMaskFlagsChanged = 1024, 2048, 4096
        appkit.NSEventTypeKeyDown, appkit.NSEventTypeKeyUp, appkit.NSEventTypeFlagsChanged = 10, 11, 12
        appkit.NSEventModifierFlagShift, appkit.NSEventModifierFlagControl = 1 << 17, 1 << 18
        appkit.NSEventModifierFlagOption, appkit.NSEventModifierFlagCommand = 1 << 19, 1 << 20
        hiservices = ModuleType('HIServices')
        hiservices.AXIsProcessTrusted = lambda: trusted
        apphelper = ModuleType('PyObjCTools.AppHelper')
        queued = []
        apphelper.callAfter = lambda callback, *args: queued.append((callback, args))
        quartz = ModuleType('Quartz')
        for name, value in {'kCGEventKeyDown': 10, 'kCGEventKeyUp': 11, 'kCGEventFlagsChanged': 12,
                'kCGSessionEventTap': 1, 'kCGHeadInsertEventTap': 0, 'kCGEventTapOptionDefault': 0,
                'kCGEventTapDisabledByTimeout': -2, 'kCGEventTapDisabledByUserInput': -1,
                'kCGKeyboardEventKeycode': 9}.items():
            setattr(quartz, name, value)
        quartz.CGEventTapCreate = Mock(return_value=object())
        quartz.CGEventTapEnable = Mock()
        quartz.CGEventGetFlags = lambda event: event.get('flags', 0)
        quartz.CGEventGetIntegerValueField = lambda event, field: event['code']
        cf = ModuleType('CoreFoundation')
        for name in ['CFMachPortCreateRunLoopSource', 'CFMachPortInvalidate', 'CFRunLoopAddSource',
                     'CFRunLoopRemoveSource', 'CFRunLoopGetMain']:
            setattr(cf, name, Mock())
        cf.kCFRunLoopCommonModes = 'common'
        hotkeys = ModuleType('core.macos_hotkeys')
        hotkeys.CarbonHotKeys = Mock()
        hotkeys.CarbonHotKeys.return_value.install.return_value = False
        with patch.dict('sys.modules', {'AppKit': appkit, 'Quartz': quartz, 'CoreFoundation': cf,
                'HIServices': hiservices, 'core.macos_hotkeys': hotkeys, 'PyObjCTools': ModuleType('PyObjCTools'), 'PyObjCTools.AppHelper': apphelper}):
            module = load_module('aura_macos_window_test', 'core/macos_window.py')
        return module, appkit, queued

    def test_event_tap_dispatches_shortcuts_and_releases_scroll_on_option_up(self):
        module, appkit, queued = self.load_macos_window()
        events = []
        listener = module.MacKeyListener(on_press=lambda key: events.append(('press', key)),
            on_release=lambda key: events.append(('release', key)), bindings=['<alt>+q', '<alt>+up'])
        with listener:
            for callback, args in list(queued):
                callback(*args)
            listener.wait()
            self.assertTrue(listener.IS_TRUSTED)
            self.assertIsNotNone(listener.tap)
            listener._tap_callback(None, 12, {'code': 58, 'flags': 1 << 19}, None)
            listener._tap_callback(None, 10, {'code': 12, 'flags': 1 << 19}, None)
            listener._tap_callback(None, 11, {'code': 12, 'flags': 1 << 19}, None)
            listener._tap_callback(None, 10, {'code': 126, 'flags': 1 << 19}, None)
            listener._tap_callback(None, 12, {'code': 61, 'flags': 0}, None)
            listener.stop()
            listener.join()
        self.assertEqual([(kind, getattr(key, 'name', None), getattr(key, 'vk', None)) for kind, key in events],
                         [('press', 'alt', None), ('press', None, 12), ('release', None, 12),
                          ('press', 'up', 126), ('release', 'alt', None)])

    def test_event_tap_consumes_only_aura_chords_including_repeat_and_key_up(self):
        module, _, _ = self.load_macos_window()
        listener = module.MacKeyListener(on_press=Mock(), on_release=Mock(), bindings=['<alt>+r'])
        ordinary = {'code': 15, 'flags': 0}
        self.assertIs(listener._tap_callback(None, 10, ordinary, None), ordinary)
        modified = {'code': 15, 'flags': 1 << 19}
        self.assertIsNone(listener._tap_callback(None, 10, modified, None))
        self.assertIsNone(listener._tap_callback(None, 10, modified, None))
        self.assertIsNone(listener._tap_callback(None, 11, ordinary, None))
        self.assertIs(listener._tap_callback(None, 10, ordinary, None), ordinary)
        queued = []
        while not listener.events.empty():
            kind, key = listener.events.get_nowait()
            if getattr(key, 'vk', None) == 15:
                queued.append(kind)
        self.assertEqual(queued, ['press', 'release'])

    def test_event_tap_refusal_never_claims_global_shortcuts_are_ready(self):
        module, _, queued = self.load_macos_window()
        module.Quartz.CGEventTapCreate.return_value = None
        with module.MacKeyListener(on_press=Mock(), on_release=Mock()) as listener:
            for callback, args in list(queued):
                callback(*args)
            listener.wait()
            self.assertFalse(listener.IS_TRUSTED)
        module.CF.CFRunLoopAddSource.assert_not_called()

    def test_key_listener_installs_no_monitors_without_permission(self):
        module, appkit, queued = self.load_macos_window(trusted=False)
        with module.MacKeyListener(on_press=Mock(), on_release=Mock()) as listener:
            self.assertFalse(listener.IS_TRUSTED)
        for callback, args in queued:
            callback(*args)
        module.Quartz.CGEventTapCreate.assert_not_called()

    def test_native_window_operations_use_main_thread_and_cocoa_coordinates(self):
        module, _, queued = self.load_macos_window()
        native = Mock()
        native.frame.return_value = SimpleNamespace(origin=SimpleNamespace(x=100, y=200))
        controls = module.MacWindowControls(SimpleNamespace(native=native))
        controls.move(20, -20)
        controls.set_transparency(0.4)
        controls.set_ghost_mode(True)
        controls.set_always_on_top(True)
        native.setFrameOrigin_.assert_not_called()
        for callback, args in queued:
            callback(*args)
        native.setFrameOrigin_.assert_called_once_with((120, 220))
        native.setAlphaValue_.assert_called_once_with(0.4)
        native.setIgnoresMouseEvents_.assert_called_once_with(True)
        native.setLevel_.assert_called_once_with(3)


if __name__ == '__main__':
    unittest.main()
