"""ScreenCaptureKit callback/selection tests with no real desktop capture."""

import asyncio
import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


class CaptureKitTests(unittest.IsolatedAsyncioTestCase):
    def backend(self):
        appkit, foundation, quartz, kit = [ModuleType(name) for name in ('AppKit', 'Foundation', 'Quartz', 'ScreenCaptureKit')]
        screens = [Mock(), Mock()]
        for screen, identifier in zip(screens, (10, 20)):
            screen.deviceDescription.return_value = {'NSScreenNumber': identifier}
        appkit.NSScreen = Mock()
        appkit.NSScreen.screens.return_value = screens
        foundation.NSMutableData = Mock()
        foundation.NSMutableData.data.return_value = bytearray(b'jpeg-bytes')
        quartz.CGImageDestinationCreateWithData = Mock(return_value=object())
        quartz.CGImageDestinationAddImage = Mock()
        quartz.CGImageDestinationFinalize = Mock(return_value=True)
        quartz.kCGImageDestinationLossyCompressionQuality = 'quality'
        display = Mock()
        display.displayID.return_value = 20
        own, other = Mock(), Mock()
        own.owningApplication.return_value.processID.return_value = 314
        other.owningApplication.return_value.processID.return_value = 777
        content = Mock()
        content.displays.return_value = [display]
        content.windows.return_value = [own, other]
        kit.SCShareableContent = Mock()
        kit.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_.side_effect = lambda desktop, on_screen, cb: cb(content, None)
        kit.SCContentFilter = Mock()
        content_filter = kit.SCContentFilter.alloc.return_value.initWithDisplay_excludingWindows_.return_value
        content_filter.contentRect.return_value = SimpleNamespace(size=SimpleNamespace(width=2000, height=1000))
        content_filter.pointPixelScale.return_value = 2
        kit.SCStreamConfiguration = Mock()
        kit.SCScreenshotManager = Mock()
        kit.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_.side_effect = lambda selected, config, cb: cb(object(), None)
        kit.SCStreamErrorUserDeclined = -3801
        helper = ModuleType('PyObjCTools.AppHelper')
        helper.callAfter = Mock(side_effect=lambda callback, *args: callback(*args))
        with patch.dict('sys.modules', {'AppKit': appkit, 'Foundation': foundation, 'Quartz': quartz,
                        'ScreenCaptureKit': kit, 'PyObjCTools': ModuleType('PyObjCTools'), 'PyObjCTools.AppHelper': helper}):
            spec = importlib.util.spec_from_file_location('aura_capturekit_test', ROOT / 'core/macos_capturekit.py')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        self.addCleanup(patch.stopall)
        patch.object(module.os, 'getpid', return_value=314).start()
        return module, kit, quartz, helper, display, own

    async def test_display_id_mapping_excludes_aura_and_encodes_without_audio_or_cursor(self):
        module, kit, quartz, helper, display, own = self.backend()
        self.assertEqual(await asyncio.to_thread(module.capture_display_jpeg, 2), b'jpeg-bytes')
        kit.SCContentFilter.alloc.return_value.initWithDisplay_excludingWindows_.assert_called_once_with(display, [own])
        config = kit.SCStreamConfiguration.alloc.return_value.init.return_value
        config.setWidth_.assert_called_once_with(2048)
        config.setHeight_.assert_called_once_with(1024)
        config.setCapturesAudio_.assert_called_once_with(False)
        config.setShowsCursor_.assert_called_once_with(False)
        quartz.CGImageDestinationFinalize.assert_called_once()
        self.assertEqual(helper.callAfter.call_count, 2)

    async def test_denied_permission_is_reported_without_attempting_capture(self):
        module, kit, _, _, _, _ = self.backend()
        error = Mock()
        error.code.return_value = -3801
        error.localizedDescription.return_value = 'Screen access denied'
        kit.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_.side_effect = lambda desktop, on_screen, cb: cb(None, error)
        with self.assertRaisesRegex(PermissionError, 'Screen access denied'):
            await asyncio.to_thread(module.capture_display_jpeg, 2)
        kit.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_.assert_not_called()

    async def test_disconnected_display_does_not_capture_another_display(self):
        module, kit, _, _, display, _ = self.backend()
        display.displayID.return_value = 99
        with self.assertRaisesRegex(RuntimeError, 'not available'):
            await asyncio.to_thread(module.capture_display_jpeg, 2)
        kit.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_.assert_not_called()

    async def test_encoder_failure_is_returned_to_the_capture_request(self):
        module, _, quartz, _, _, _ = self.backend()
        quartz.CGImageDestinationFinalize.return_value = False
        with self.assertRaisesRegex(RuntimeError, 'Cannot encode'):
            await asyncio.to_thread(module.capture_display_jpeg, 2)

    async def test_timeout_prevents_late_shareable_content_from_starting_capture(self):
        module, kit, _, _, _, _ = self.backend()
        share = kit.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_
        share.side_effect = None
        with self.assertRaisesRegex(TimeoutError, 'timed out'):
            await asyncio.to_thread(module.capture_display_jpeg, 2, .01)
        share.call_args.args[2](Mock(), None)
        kit.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_.assert_not_called()
