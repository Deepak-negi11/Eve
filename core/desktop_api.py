"""Small pywebview bridge for keyboard exit from the frameless setup window."""

from urllib.parse import urlsplit


class DesktopAPI:
    def __init__(self, app_url):
        self._origin = urlsplit(app_url).netloc
        self._window = None

    def quit(self):
        if not self._window:
            return False
        location = urlsplit(self._window.get_current_url() or '')
        if location.scheme != 'http' or location.netloc != self._origin:
            return False
        self._window.destroy()
        return True
