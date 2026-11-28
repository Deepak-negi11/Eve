"""Native macOS integration for Aura: menu bar item, Keep Running, and reopen.

Everything here runs on Cocoa's main thread. The menu bar item never activates
Aura, so the app you are working in keeps keyboard focus while you use it.
"""

import os
import subprocess
import sys
import threading

import AppKit
import Foundation
import objc

from core import macos_agent
from core.app_paths import is_bundled_app, log_dir, overlay_config_path

SCREEN_RECORDING_SETTINGS = 'x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture'
OPTION = AppKit.NSEventModifierFlagOption
SHIFT = AppKit.NSEventModifierFlagShift
LAUNCH = AppKit.NSEventModifierFlagControl | OPTION | AppKit.NSEventModifierFlagCommand


class KeepRunning:
    """Menu state for the launchd agent: restart after crashes and start at login."""

    def __init__(self):
        self.available = is_bundled_app()

    def enabled(self):
        return self.available and macos_agent.is_enabled()

    def set_enabled(self, enabled):
        macos_agent.mark_keep_running_choice()
        if enabled:
            if not macos_agent.is_managed_launch():
                # launchd takes over once this unmanaged copy has quit.
                macos_agent.enable_after_exit(sys.executable, os.getpid())
                return 'handoff'
            error = macos_agent.enable(sys.executable)
            if error:
                print(f'⚠️ Keep Running could not be enabled: {error}')
                return False
            return True
        # From the managed app this stops Aura; reopen it from Applications.
        macos_agent.disable()
        return True


class AuraMenuTarget(AppKit.NSObject):
    """Receives menu actions. Its manager and window are set after init."""

    def initWithManager_window_(self, manager, window):
        self = objc.super(AuraMenuTarget, self).init()
        if self is None:
            return None
        self.manager = manager
        self.window = window
        self.keep_running = KeepRunning()
        self.keep_running_item = None
        return self

    def showOverlay_(self, sender):
        self.manager.reveal_overlay()

    def toggleOverlay_(self, sender):
        self.manager.toggle_visibility()

    def captureScreen_(self, sender):
        if self.manager.summon_overlay():
            self.manager.send_vision_command('capture_screenshot')

    def analyzeCaptures_(self, sender):
        self.manager.send_vision_command('process_screenshots')

    def clearCaptures_(self, sender):
        self.manager.send_vision_command('reset_screenshot_queue')

    def newChat_(self, sender):
        self.manager.send_interview_command('new_chat')

    def reloadSettings_(self, sender):
        self.manager.send_interview_command('reset_interview')

    def setOpacity_(self, sender):
        self.manager.set_transparency(sender.tag() / 100.0)

    def editInstructions_(self, sender):
        subprocess.Popen(['/usr/bin/open', '-t', str(overlay_config_path())])

    def openLogs_(self, sender):
        folder = log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        AppKit.NSWorkspace.sharedWorkspace().openURL_(Foundation.NSURL.fileURLWithPath_(str(folder)))

    def openScreenRecordingSettings_(self, sender):
        AppKit.NSWorkspace.sharedWorkspace().openURL_(Foundation.NSURL.URLWithString_(SCREEN_RECORDING_SETTINGS))

    def toggleKeepRunning_(self, sender):
        result = self.keep_running.set_enabled(not self.keep_running.enabled())
        if result == 'handoff':
            self._quit()
        self.refresh()

    def _quit(self):
        self.manager.quit_requested = True
        # pywebview's destroy waits on the main thread, which is running this action.
        threading.Thread(target=self.window.destroy, daemon=True, name='Aura quit').start()

    def quit_(self, sender):
        self._quit()

    def menuNeedsUpdate_(self, menu):
        self.refresh()

    def refresh(self):
        if self.keep_running_item is not None:
            on = self.keep_running.enabled()
            self.keep_running_item.setState_(AppKit.NSControlStateValueOn if on else AppKit.NSControlStateValueOff)


def _item(menu, title, action, target, key='', modifiers=0, tag=0):
    item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
    item.setTarget_(target)
    if key:
        item.setKeyEquivalentModifierMask_(modifiers)
    if tag:
        item.setTag_(tag)
    menu.addItem_(item)
    return item


def build_status_menu(target):
    menu = AppKit.NSMenu.alloc().initWithTitle_('Aura')
    menu.setAutoenablesItems_(False)
    menu.setDelegate_(target)
    _item(menu, 'Show Overlay', 'showOverlay:', target, 'a', LAUNCH)
    _item(menu, 'Hide / Show Overlay', 'toggleOverlay:', target, 'z', OPTION)
    menu.addItem_(AppKit.NSMenuItem.separatorItem())
    _item(menu, 'Capture Screen', 'captureScreen:', target, 'r', OPTION)
    _item(menu, 'Analyze Captures', 'analyzeCaptures:', target, 'p', OPTION)
    _item(menu, 'Clear Captures', 'clearCaptures:', target, 'r', OPTION | SHIFT)
    _item(menu, 'New Chat', 'newChat:', target, 'n', OPTION)
    menu.addItem_(AppKit.NSMenuItem.separatorItem())
    opacity = AppKit.NSMenu.alloc().initWithTitle_('Opacity')
    for percent, key in ((10, '1'), (70, '2'), (100, '3')):
        _item(opacity, f'{percent}%', 'setOpacity:', target, key, OPTION, tag=percent)
    parent = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_('Opacity', None, '')
    parent.setSubmenu_(opacity)
    menu.addItem_(parent)
    menu.addItem_(AppKit.NSMenuItem.separatorItem())
    _item(menu, 'Edit Instructions…', 'editInstructions:', target)
    _item(menu, 'Reload Settings', 'reloadSettings:', target, 'o', OPTION)
    _item(menu, 'Screen Recording Settings…', 'openScreenRecordingSettings:', target)
    _item(menu, 'Open Logs', 'openLogs:', target)
    menu.addItem_(AppKit.NSMenuItem.separatorItem())
    keep = _item(menu, 'Keep Running (start at login, restart if it stops)', 'toggleKeepRunning:', target)
    keep.setEnabled_(target.keep_running.available)
    target.keep_running_item = keep
    menu.addItem_(AppKit.NSMenuItem.separatorItem())
    _item(menu, 'Quit Aura', 'quit:', target, 'q', OPTION | SHIFT)
    target.refresh()
    return menu


_installed = {}


def install_status_item(manager, window):
    """Add Aura's menu bar icon. Call once, on the main thread, after the app starts."""
    if 'item' in _installed:
        return _installed['item']
    target = AuraMenuTarget.alloc().initWithManager_window_(manager, window)
    item = AppKit.NSStatusBar.systemStatusBar().statusItemWithLength_(AppKit.NSVariableStatusItemLength)
    image = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_('sparkles', 'Aura')
    if image is not None:
        image.setTemplate_(True)
        item.button().setImage_(image)
    else:
        item.button().setTitle_('Aura')
    item.button().setToolTip_('Aura')
    item.setMenu_(build_status_menu(target))
    target.refresh()
    # Keep Python references alive for the lifetime of the app.
    _installed.update(item=item, target=target)
    return item


def install_reopen_handler(delegate_class, reveal):
    """Opening Aura again (Spotlight, Launchpad, Finder) reveals the running overlay."""
    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, has_visible):
        try:
            reveal()
        except Exception as error:
            print(f'⚠️ Could not reveal Aura on reopen: {error}')
        return False

    method = objc.selector(applicationShouldHandleReopen_hasVisibleWindows_,
                           selector=b'applicationShouldHandleReopen:hasVisibleWindows:',
                           signature=b'Z@:@Z')
    objc.classAddMethods(delegate_class, [method])
