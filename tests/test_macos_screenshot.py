"""Native macOS screenshots, without Screen Recording permission or a display."""

import os
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

import test_macos_keyboard_integration as keyboard_integration


class NativeScreenshotTests(unittest.TestCase):
    def load_screenshot(self, allowed=True):
        quartz = ModuleType('Quartz')
        quartz.CGPreflightScreenCaptureAccess = lambda: allowed
        quartz.CGRequestScreenCaptureAccess = Mock(return_value=False)
        legacy = ModuleType('core.macos_capturekit')
        legacy.capture_display_jpeg = None
        with patch.dict('sys.modules', {'Quartz': quartz, 'core.macos_capturekit': legacy}):
            return keyboard_integration.load_module('aura_macos_screenshot_test', 'core/macos_screenshot.py'), quartz

    def test_capture_runs_silent_screencapture_and_removes_temp_file(self):
        module, _ = self.load_screenshot()
        paths = []

        def run(args, **kwargs):
            paths.append(args[-1])
            with open(args[-1], 'wb') as f:
                f.write(b'jpeg-bytes')

        with patch.object(module.subprocess, 'run', side_effect=run) as fake_run:
            self.assertEqual(module.capture_main_display(), b'jpeg-bytes')
        self.assertEqual(fake_run.call_args.args[0][:6], ['/usr/sbin/screencapture', '-x', '-D', '1', '-t', 'jpg'])
        self.assertFalse(os.path.exists(paths[0]))

    def test_missing_permission_asks_once_and_raises_help(self):
        module, quartz = self.load_screenshot(allowed=False)
        for _ in range(3):
            with self.assertRaises(PermissionError) as raised:
                module.ensure_permission()
        quartz.CGRequestScreenCaptureAccess.assert_called_once()
        self.assertIn('Screen Recording', str(raised.exception))

    def test_permission_granted_on_first_request_does_not_need_another_shortcut(self):
        module, quartz = self.load_screenshot(allowed=False)
        quartz.CGRequestScreenCaptureAccess.return_value = True
        module.ensure_permission()
        quartz.CGRequestScreenCaptureAccess.assert_called_once()

    def test_failed_capture_removes_its_temp_file(self):
        module, _ = self.load_screenshot()
        paths = []

        def fail(args, **kwargs):
            paths.append(args[-1])
            raise module.subprocess.TimeoutExpired(args, 10)

        with patch.object(module.subprocess, 'run', side_effect=fail):
            with self.assertRaises(module.subprocess.TimeoutExpired):
                module.capture_main_display()
        self.assertFalse(os.path.exists(paths[0]))

    def test_modern_capture_uses_the_same_process_and_never_falls_back_on_denial(self):
        module, _ = self.load_screenshot()
        module.capture_display_jpeg = Mock(return_value=b'native-jpeg')
        with patch.object(module.subprocess, 'run') as legacy:
            self.assertEqual(module.capture_display(2), b'native-jpeg')
            module.capture_display_jpeg.assert_called_once_with(2)
            module.capture_display_jpeg.side_effect = PermissionError('denied')
            with self.assertRaises(module.ScreenCapturePermissionError):
                module.capture_display(2)
        legacy.assert_not_called()


class CaptureWithoutOverlayTests(unittest.TestCase):
    def load_capture(self, permission_error=None):
        keyboard_tests = keyboard_integration.MacKeyboardIntegrationTests()
        self.addCleanup(keyboard_tests.doCleanups)
        _, manager, _ = keyboard_tests.load_manager()
        screenshot = ModuleType('core.macos_screenshot')
        screenshot.ensure_permission = Mock(side_effect=permission_error)
        screenshot.capture_display = Mock(return_value=b'jpeg-bytes')
        modules = patch.dict('sys.modules', {'core.macos_screenshot': screenshot})
        modules.start()
        self.addCleanup(modules.stop)
        manager.mac_controls = Mock()
        manager.mac_controls.get_display_index.return_value = 2
        manager.current_transparency = 0.7
        return manager, screenshot

    def test_overlay_is_hidden_during_capture_and_restored(self):
        manager, screenshot = self.load_capture()
        order = []
        manager.mac_controls.set_transparency.side_effect = lambda value: order.append(value)
        screenshot.capture_display.side_effect = lambda display: order.append('capture') or b'jpeg-bytes'
        self.assertEqual(manager.capture_screen(), b'jpeg-bytes')
        self.assertEqual(order, [0.0, 'capture', 0.7])
        screenshot.capture_display.assert_called_once_with(2)

    def test_missing_permission_never_hides_the_overlay(self):
        manager, screenshot = self.load_capture(permission_error=PermissionError('allow it'))
        with self.assertRaises(PermissionError):
            manager.capture_screen()
        manager.mac_controls.set_transparency.assert_not_called()
        screenshot.capture_display.assert_not_called()


if __name__ == '__main__':
    unittest.main()
