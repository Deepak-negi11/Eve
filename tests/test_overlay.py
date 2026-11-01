"""Keyboard overlay tests: no native windows, screenshots or privacy prompts."""

import unittest
from types import SimpleNamespace, ModuleType
from unittest.mock import Mock, patch

from core.overlay_geometry import overlay_frame
from core.desktop_api import DesktopAPI
import test_macos_keyboard_integration as keyboard_tests


def rect(x=0, y=0, width=1440, height=900):
    return SimpleNamespace(origin=SimpleNamespace(x=x, y=y), size=SimpleNamespace(width=width, height=height))


class OverlayGeometryTests(unittest.TestCase):
    def test_secondary_display_left_of_primary_keeps_overlay_on_that_display(self):
        x, y, width, height = overlay_frame((-1440, -200, 1440, 900))
        self.assertGreaterEqual(x, -1440)
        self.assertLessEqual(x + width, 0)
        self.assertGreaterEqual(y, -200)
        self.assertLessEqual(y + height, 700)

    def test_small_display_clamps_width_and_height(self):
        x, y, width, height = overlay_frame((0, 0, 480, 320))
        self.assertGreater(x, 0)
        self.assertGreater(y, 0)
        self.assertLess(x + width, 480)
        self.assertLess(y + height, 320)


class NativeOverlayTests(unittest.TestCase):
    def controls(self):
        helper = keyboard_tests.MacKeyboardIntegrationTests()
        module, appkit, _ = helper.load_macos_window()
        for index, name in enumerate(['NSWindowCollectionBehaviorCanJoinAllSpaces',
                'NSWindowCollectionBehaviorFullScreenAuxiliary', 'NSWindowCollectionBehaviorStationary',
                'NSWindowCollectionBehaviorIgnoresCycle', 'NSWindowCollectionBehaviorCanJoinAllApplications']):
            setattr(appkit, name, 1 << index)
        appkit.NSWindowStyleMaskBorderless = 0
        appkit.NSMakeRect = rect
        appkit.NSMakeSize = lambda w, h: (w, h)
        appkit.NSApp = Mock()
        appkit.NSColor = Mock()
        screens = [Mock(), Mock()]
        screens[0].frame.return_value = rect()
        screens[1].frame.return_value = rect(-1440, -200)
        screens[1].visibleFrame.return_value = rect(-1440, -200)
        appkit.NSScreen = Mock()
        appkit.NSScreen.screens.return_value = screens
        appkit.NSEvent.mouseLocation.return_value = SimpleNamespace(x=-1000, y=400)
        appkit.NSPointInRect = lambda p, r: (r.origin.x <= p.x < r.origin.x + r.size.width
                                           and r.origin.y <= p.y < r.origin.y + r.size.height)
        native = Mock()
        native.styleMask.return_value = 15
        native.frame.return_value = rect(100, 100, 1000, 750)
        native.collectionBehavior.return_value = 0
        native.minSize.return_value = (200, 100)
        return module.MacWindowControls(SimpleNamespace(native=native)), native, appkit

    def test_enter_is_borderless_click_through_and_does_not_activate_an_app(self):
        controls, native, appkit = self.controls()
        controls.set_overlay_mode(True)
        self.assertTrue(controls.overlay_enabled)
        self.assertIs(native.focus, False)
        native.setStyleMask_.assert_called_once_with(0)
        native.setOpaque_.assert_called_once_with(False)
        native.setBackgroundColor_.assert_called_once_with(appkit.NSColor.clearColor.return_value)
        native.setHasShadow_.assert_called_once_with(False)
        native.setAlphaValue_.assert_called_once_with(.1)
        native.setIgnoresMouseEvents_.assert_called_once_with(True)
        native.setCollectionBehavior_.assert_called_once_with(31)
        native.makeKeyAndOrderFront_.assert_not_called()
        appkit.NSApp.activateIgnoringOtherApps_.assert_not_called()
        self.assertLess(native.setFrame_display_.call_args.args[0].origin.x, 0)

    def test_summon_repositions_to_pointer_display_without_key_activation(self):
        controls, native, appkit = self.controls()
        controls.set_overlay_mode(True)
        native.reset_mock()
        controls.summon()
        native.setFrame_display_.assert_called_once()
        native.orderFrontRegardless.assert_called_once()
        native.makeKeyAndOrderFront_.assert_not_called()
        appkit.NSApp.activateIgnoringOtherApps_.assert_not_called()
        self.assertEqual(controls.get_display_index(), 2)

    def test_launch_reveal_uses_ten_percent_and_keeps_mouse_pass_through(self):
        controls, native, appkit = self.controls()
        appkit.NSStatusWindowLevel = 25
        controls.set_overlay_mode(True)
        native.reset_mock()
        native.isMiniaturized.return_value = True
        controls.reveal()
        appkit.NSApp.unhideWithoutActivation.assert_called_once()
        native.deminiaturize_.assert_called_once_with(None)
        native.setAlphaValue_.assert_called_once_with(.1)
        native.setLevel_.assert_called_once_with(25)
        native.setIgnoresMouseEvents_.assert_called_once_with(True)
        native.orderFrontRegardless.assert_called_once()
        native.makeKeyAndOrderFront_.assert_not_called()

    def test_native_diagnostics_report_visibility_space_and_real_window_opacity(self):
        controls, native, _ = self.controls()
        native.isVisible.return_value = False
        native.isOnActiveSpace.return_value = False
        native.alphaValue.return_value = .05
        native.level.return_value = 3
        state = controls.get_state()
        self.assertFalse(state['visible'])
        self.assertFalse(state['on_active_space'])
        self.assertEqual(state['opacity'], .05)
        self.assertEqual(state['frame']['width'], 1000)

    def test_overlay_cannot_be_switched_back_to_a_clickable_window(self):
        controls, native, appkit = self.controls()
        controls.set_overlay_mode(True)
        with self.assertRaisesRegex(RuntimeError, 'permanent click-through'):
            controls.set_overlay_mode(False)
        self.assertTrue(controls.overlay_enabled)
        self.assertIs(native.focus, False)
        self.assertEqual(native.setIgnoresMouseEvents_.call_args.args, (True,))
        native.makeKeyAndOrderFront_.assert_not_called()

    def test_failed_placement_keeps_mouse_pass_through_and_non_key_focus(self):
        controls, native, appkit = self.controls()
        appkit.NSScreen.screens.return_value = []
        with self.assertRaisesRegex(RuntimeError, 'No display'):
            controls.set_overlay_mode(True)
        self.assertFalse(controls.overlay_enabled)
        self.assertIs(native.focus, False)
        self.assertEqual(native.setIgnoresMouseEvents_.call_args.args, (True,))


class OverlayKeyboardTests(unittest.TestCase):
    def manager(self, events=None):
        helper = keyboard_tests.MacKeyboardIntegrationTests()
        self.addCleanup(helper.doCleanups)
        _, manager, _ = helper.load_manager(events=events)
        manager.mac_controls = Mock()
        return manager

    def test_startup_is_click_through_even_without_global_keyboard_access(self):
        manager = self.manager()
        manager.set_overlay_mode(True, show=False)
        self.assertTrue(manager.overlay_enabled)
        manager.mac_controls.set_overlay_mode.assert_called_once_with(True, show=False)

    def test_live_overlay_cannot_be_made_clickable_by_ghost_toggle(self):
        manager = self.manager()
        manager.global_hotkeys_active = True
        manager.set_overlay_mode(True)
        manager.toggle_ghost_mode()
        self.assertTrue(manager.is_ghost_mode)
        manager.mac_controls.set_ghost_mode.assert_not_called()
        with self.assertRaisesRegex(RuntimeError, 'overlay-only'):
            manager.set_overlay_mode(False)
        self.assertTrue(manager.is_ghost_mode)

    def test_summon_shortcut_captures_once_and_shift_r_only_clears(self):
        alt, shift = SimpleNamespace(name='alt'), SimpleNamespace(name='shift')
        r = SimpleNamespace(name=None, vk=15, char='®')
        manager = self.manager([('on_press', alt), ('on_press', r), ('on_press', r),
            ('on_release', r), ('on_press', shift), ('on_press', r)])
        manager.overlay_enabled = True
        manager.send_vision_command = Mock()
        manager._start_hotkey_listener_thread()
        manager.mac_controls.summon.assert_called_once()
        self.assertEqual([call.args[0] for call in manager.send_vision_command.call_args_list],
                         ['capture_screenshot', 'reset_screenshot_queue'])

    def test_keyboard_escape_hides_without_opening_settings_and_shift_q_quits(self):
        manager = self.manager([('on_press', SimpleNamespace(name='alt')),
            ('on_press', SimpleNamespace(name=None, vk=53, char=None)),
            ('on_release', SimpleNamespace(name=None, vk=53, char=None)),
            ('on_press', SimpleNamespace(name='shift')),
            ('on_press', SimpleNamespace(name=None, vk=12, char='Q'))])
        manager.send_interview_command = Mock()
        manager._start_hotkey_listener_thread()
        manager.send_interview_command.assert_not_called()
        manager.mac_controls.toggle_visibility.assert_called_once()
        manager.window.destroy.assert_called_once()


class DesktopBridgeTests(unittest.TestCase):
    def test_quit_bridge_is_limited_to_the_aura_origin(self):
        bridge = DesktopAPI('http://127.0.0.1:8002')
        bridge._window = Mock()
        bridge._window.get_current_url.return_value = 'https://example.com'
        self.assertFalse(bridge.quit())
        bridge._window.destroy.assert_not_called()
        bridge._window.get_current_url.return_value = 'http://127.0.0.1:8002/'
        self.assertTrue(bridge.quit())
        bridge._window.destroy.assert_called_once()


class OverlayApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_opacity_presets_reach_native_window_with_exact_alpha(self):
        helper = keyboard_tests.MacKeyboardIntegrationTests()
        self.addCleanup(helper.doCleanups)
        module, manager, _ = helper.load_manager()
        manager.mac_controls = Mock()
        with patch.dict('sys.modules', {'window_manager': module}):
            api = keyboard_tests.load_module('aura_opacity_api_test', 'api/config_api.py')
        for route, alpha in [(api.make_transparent, .1), (api.make_semi_transparent, .7),
                             (api.make_opaque, 1.)]:
            with self.subTest(alpha=alpha):
                result = await route()
                self.assertTrue(result['success'])
                self.assertEqual(manager.current_transparency, alpha)
                self.assertEqual(manager.mac_controls.set_transparency.call_args.args, (alpha,))

    def api(self):
        manager = Mock(overlay_enabled=False, global_hotkeys_active=False, is_macos=True)
        module = ModuleType('window_manager')
        module.window_manager = manager
        with patch.dict('sys.modules', {'window_manager': module}):
            api = keyboard_tests.load_module('aura_overlay_api_test', 'api/config_api.py')
        return api, manager

    async def test_accessibility_refusal_is_a_403_with_actionable_help(self):
        api, manager = self.api()
        manager.set_overlay_mode.side_effect = PermissionError('Enable Accessibility')
        with self.assertRaises(api.HTTPException) as raised:
            await api.configure_overlay(api.OverlayRequest(enabled=True))
        self.assertEqual(raised.exception.status_code, 403)
        self.assertIn('Accessibility', raised.exception.detail)

    async def test_summon_outside_live_overlay_does_not_capture(self):
        api, manager = self.api()
        manager.summon_overlay.return_value = False
        with self.assertRaises(api.HTTPException) as raised:
            await api.summon_overlay()
        self.assertEqual(raised.exception.status_code, 409)
        manager.capture_screen.assert_not_called()
