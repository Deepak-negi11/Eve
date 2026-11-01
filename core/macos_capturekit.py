"""Capture a display inside Aura using Apple's ScreenCaptureKit screenshot API."""

import os
from threading import Event, current_thread, main_thread

import AppKit
import Foundation
import Quartz
import ScreenCaptureKit as CaptureKit
from PyObjCTools.AppHelper import callAfter

if not hasattr(CaptureKit, 'SCScreenshotManager'):
    raise ImportError('ScreenCaptureKit screenshots require macOS 14 or newer')


def capture_display_jpeg(display_index=1, timeout=10):
    if current_thread() is main_thread():
        raise RuntimeError('Screen capture must run on a worker so the Cocoa loop stays responsive')
    done, cancelled = Event(), Event()
    result = {}

    def finish(error=None, data=None):
        if cancelled.is_set():
            return
        result.update(error=error, data=data)
        done.set()

    def failure(error):
        description = str(error.localizedDescription())
        if error.code() == getattr(CaptureKit, 'SCStreamErrorUserDeclined', -3801):
            return PermissionError(description)
        return RuntimeError('ScreenCaptureKit: ' + description)

    def image_ready(image, error):
        if cancelled.is_set():
            return
        try:
            if error:
                raise failure(error)
            if image is None:
                raise RuntimeError('ScreenCaptureKit returned no image')
            data = Foundation.NSMutableData.data()
            destination = Quartz.CGImageDestinationCreateWithData(data, 'public.jpeg', 1, None)
            if destination is None:
                raise RuntimeError('Cannot create the screenshot encoder')
            Quartz.CGImageDestinationAddImage(destination, image, {Quartz.kCGImageDestinationLossyCompressionQuality: .8})
            if not Quartz.CGImageDestinationFinalize(destination):
                raise RuntimeError('Cannot encode the screenshot')
            finish(data=bytes(data))
        except Exception as exc:
            finish(error=exc)

    def select_display(content, error):
        if cancelled.is_set():
            return
        try:
            if error:
                raise failure(error)
            screens = list(AppKit.NSScreen.screens())
            if not 1 <= display_index <= len(screens):
                raise RuntimeError('The selected display is no longer connected')
            display_id = int(screens[display_index - 1].deviceDescription()['NSScreenNumber'])
            display = next((item for item in content.displays() if item.displayID() == display_id), None)
            if display is None:
                raise RuntimeError('The selected display is not available for capture')
            own_windows = [window for window in content.windows()
                           if window.owningApplication() is not None and window.owningApplication().processID() == os.getpid()]
            content_filter = CaptureKit.SCContentFilter.alloc().initWithDisplay_excludingWindows_(display, own_windows)
            configuration = CaptureKit.SCStreamConfiguration.alloc().init()
            rect, pixel_scale = content_filter.contentRect(), content_filter.pointPixelScale()
            width, height = rect.size.width * pixel_scale, rect.size.height * pixel_scale
            scale = min(1, 2048 / max(width, height))
            configuration.setWidth_(max(1, round(width * scale)))
            configuration.setHeight_(max(1, round(height * scale)))
            configuration.setCapturesAudio_(False)
            configuration.setShowsCursor_(False)
            CaptureKit.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_(content_filter, configuration, image_ready)
        except Exception as exc:
            finish(error=exc)

    def content_ready(content, error):
        # Screen enumeration/configuration belongs to Cocoa's main thread.
        callAfter(select_display, content, error)

    def start():
        if cancelled.is_set():
            return
        try:
            CaptureKit.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(True, True, content_ready)
        except Exception as exc:
            finish(error=exc)

    callAfter(start)
    if not done.wait(timeout):
        cancelled.set()
        raise TimeoutError('ScreenCaptureKit screenshot timed out')
    if result.get('error') is not None:
        raise result['error']
    if not result.get('data'):
        raise RuntimeError('ScreenCaptureKit returned an empty image')
    return result['data']
