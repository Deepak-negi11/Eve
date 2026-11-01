"""Start pywebview's Cocoa overlay without activating the app underneath it.

pywebview's standard first_show() explicitly activates NSApplication, including
for focus=False windows. This small backend subclass omits that activation and
uses orderFrontRegardless for the already-prepared, non-key native window.
"""


def install_overlay_startup(backend=None):
    if backend is None:
        from webview.platforms import cocoa as backend
    original = backend.BrowserView
    # Accessory apps have windows but no Dock icon or Command-Tab entry.
    # This is a normal application policy; the Python process remains visible
    # in Activity Monitor and can be stopped there.
    if not original.app.setActivationPolicy_(backend.AppKit.NSApplicationActivationPolicyAccessory):
        raise RuntimeError('macOS could not configure Aura as an accessory app')
    if getattr(original, '_aura_overlay_startup', False):
        return

    class OverlayBrowserView(original):
        _aura_overlay_startup = True

        def first_show(self):
            if not self.hidden:
                self.window.orderFrontRegardless()
            self.shown.set()
            if not self.app.isRunning():
                self.app.setMainMenu_(self._recreate_menus(self.menu))
                self.app.run()

    backend.BrowserView = OverlayBrowserView
