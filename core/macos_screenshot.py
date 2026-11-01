"""Native screen capture for vision mode on macOS.

WKWebView cannot capture other apps. Prefer ScreenCaptureKit inside the already
approved Aura process; keep the system tool only for older macOS versions.
"""

import os
import subprocess
import tempfile
from threading import Lock

from Quartz import CGPreflightScreenCaptureAccess, CGRequestScreenCaptureAccess
try:
    from core.macos_capturekit import capture_display_jpeg
except ImportError:
    capture_display_jpeg = None

CAPTURE_BACKEND = 'ScreenCaptureKit' if capture_display_jpeg is not None else 'legacy-screencapture'

PERMISSION_HELP = (
    "In System Settings → Privacy & Security → Screen & System Audio Recording "
    "(or Screen Recording), enable the app that launched Aura, such as Terminal "
    "or Python if listed. Quit Aura with Option+Shift+Q, then run aura again."
)


_permission_requested = False
_permission_lock = Lock()


class ScreenCapturePermissionError(PermissionError):
    pass


def ensure_permission():
    global _permission_requested
    with _permission_lock:
        if CGPreflightScreenCaptureAccess():
            return
        # Request OS consent once per app run, not on every capture shortcut.
        if not _permission_requested:
            _permission_requested = True
            if CGRequestScreenCaptureAccess():
                return
        raise ScreenCapturePermissionError(PERMISSION_HELP)


def capture_display(display_index=1):
    """Return a JPEG of one display, without opening a window selection picker."""
    if not isinstance(display_index, int) or isinstance(display_index, bool) or display_index < 1:
        raise ValueError('Invalid display index')
    if capture_display_jpeg is not None:
        try:
            return capture_display_jpeg(display_index)
        except PermissionError as error:
            raise ScreenCapturePermissionError(PERMISSION_HELP) from error
    return _capture_display_legacy(display_index)


def _capture_display_legacy(display_index):
    fd, path = tempfile.mkstemp(prefix='aura-screenshot-', suffix='.jpg')
    os.close(fd)
    try:
        # -D selects the display resolved under the pointer on AppKit’s main thread.
        subprocess.run(['/usr/sbin/screencapture', '-x', '-D', str(display_index), '-t', 'jpg', path],
                       check=True, capture_output=True, timeout=10)
        with open(path, 'rb') as f:
            image = f.read()
    finally:
        os.unlink(path)
    if not image:
        raise RuntimeError('screencapture produced an empty image')
    return image


def capture_main_display():
    """Compatibility helper for callers explicitly asking for the main display."""
    return capture_display(1)
