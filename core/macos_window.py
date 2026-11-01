"""Native window operations used by Mac keyboard shortcuts.

All AppKit work is scheduled on the main UI thread. Capture exclusion and
Windows screen-sharing indicator controls are deliberately not implemented here.
"""

import queue
import threading

import AppKit
import Quartz
import CoreFoundation as CF
from core.keyboard_shortcuts import MAC_KEY_CODES
from core.macos_hotkeys import CarbonHotKeys
from core.overlay_geometry import overlay_frame
from core.overlay_config import DEFAULT_OVERLAY_OPACITY
from types import SimpleNamespace

from AppKit import (
    NSEventModifierFlagCommand, NSEventModifierFlagControl, NSEventModifierFlagOption,
    NSEventModifierFlagShift,
    NSFloatingWindowLevel, NSNormalWindowLevel, NSMakePoint,
)
from HIServices import AXIsProcessTrusted
from PyObjCTools.AppHelper import callAfter

# Modifier and arrow key codes, mapped to the names pynput would report.
MODIFIER_KEYS = {
    58: ('alt', NSEventModifierFlagOption), 61: ('alt', NSEventModifierFlagOption),
    56: ('shift', NSEventModifierFlagShift), 60: ('shift', NSEventModifierFlagShift),
    59: ('ctrl', NSEventModifierFlagControl), 62: ('ctrl', NSEventModifierFlagControl),
    55: ('cmd', NSEventModifierFlagCommand), 54: ('cmd', NSEventModifierFlagCommand),
}
ARROW_KEYS = {123: 'left', 124: 'right', 125: 'down', 126: 'up'}
_STOP = object()


class MacKeyListener:
    """Register Aura chords on the main thread and queue worker callbacks.

    Ordinary typing is never monitored by the registered shortcut backend.
    A permission-granted event tap is available if registration fails.
    """

    IS_TRUSTED = False

    def __init__(self, on_press, on_release, bindings=()):
        self.on_press = on_press
        self.on_release = on_release
        self.combinations = list(bindings)
        self.backend = None
        self.registered = None
        self.registered_active = set()
        self.bindings = {frozenset(part.strip('<>') for part in binding.split('+')) for binding in bindings}
        self.events = queue.Queue()
        self.tap = self.source = None
        self.ready = threading.Event()
        self.stopping = False
        self.consumed = set()
        self.modifiers = set()

    def __enter__(self):
        callAfter(self._install)
        return self

    def __exit__(self, *exc):
        self.stop()
        return False

    def wait(self):
        if not self.ready.wait(5):
            self.stop()
            raise TimeoutError('Global keyboard controls could not start')

    def stop(self):
        self.stopping = True
        self.events.put(_STOP)
        callAfter(self._remove)

    def join(self):
        while (item := self.events.get()) is not _STOP:
            kind, key = item
            (self.on_press if kind == 'press' else self.on_release)(key)

    def _install(self):
        try:
            if self.stopping:
                return
            try:
                self._install_registered()
            except Exception as error:
                print(f'Could not register global shortcuts: {error}')
                if self.registered:
                    self.registered.close()
            if self.IS_TRUSTED or not AXIsProcessTrusted():
                return
            mask = sum(1 << event for event in (Quartz.kCGEventKeyDown, Quartz.kCGEventKeyUp, Quartz.kCGEventFlagsChanged))
            self.tap = Quartz.CGEventTapCreate(Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap,
                Quartz.kCGEventTapOptionDefault, mask, self._tap_callback, None)
            if self.tap is None:
                return
            self.source = CF.CFMachPortCreateRunLoopSource(None, self.tap, 0)
            if self.source is None:
                CF.CFMachPortInvalidate(self.tap)
                self.tap = None
                return
            CF.CFRunLoopAddSource(CF.CFRunLoopGetMain(), self.source, CF.kCFRunLoopCommonModes)
            Quartz.CGEventTapEnable(self.tap, True)
            self.IS_TRUSTED = True
            self.backend = 'event-tap'
        finally:
            self.ready.set()

    def _install_registered(self):
        self.registered = CarbonHotKeys(self.combinations, self._registered_event)
        self.IS_TRUSTED = bool(self.registered.install())
        self.backend = 'registered-hotkeys' if self.IS_TRUSTED else None

    def _registered_event(self, tokens, code, pressed):
        if pressed:
            self.registered_active.add(tokens)
            modifiers = set().union(*(chord & {'alt', 'shift', 'cmd', 'ctrl'} for chord in self.registered_active))
            self._sync_modifiers(sum(flag for name, flag in set(MODIFIER_KEYS.values()) if name in modifiers))
            self.events.put(('press', self._key(code)))
        else:
            self.events.put(('release', self._key(code)))
            self.registered_active.discard(tokens)
            modifiers = set().union(*(chord & {'alt', 'shift', 'cmd', 'ctrl'} for chord in self.registered_active))
            self._sync_modifiers(sum(flag for name, flag in set(MODIFIER_KEYS.values()) if name in modifiers))

    def _remove(self):
        self.IS_TRUSTED = False
        if self.registered:
            self.registered.close()
        if self.source is not None:
            CF.CFRunLoopRemoveSource(CF.CFRunLoopGetMain(), self.source, CF.kCFRunLoopCommonModes)
            self.source = None
        if self.tap is not None:
            CF.CFMachPortInvalidate(self.tap)
            self.tap = None

    def _sync_modifiers(self, flags):
        current = {name for name, flag in MODIFIER_KEYS.values() if flags & flag}
        for name in sorted(self.modifiers - current):
            self.events.put(('release', SimpleNamespace(name=name)))
        for name in sorted(current - self.modifiers):
            self.events.put(('press', SimpleNamespace(name=name)))
        self.modifiers = current

    def _tap_callback(self, proxy, event_type, event, refcon):
        if event_type in (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput):
            self._sync_modifiers(0)
            for code in self.consumed:
                self.events.put(('release', self._key(code)))
            self.consumed.clear()
            Quartz.CGEventTapEnable(self.tap, True)
            return event
        flags = Quartz.CGEventGetFlags(event)
        self._sync_modifiers(flags)
        code = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode)
        if event_type == Quartz.kCGEventKeyDown:
            token = ARROW_KEYS.get(code) or MAC_KEY_CODES.get(code)
            if code in self.consumed:
                return None  # Consume OS repeat without toggling again.
            if token and frozenset(self.modifiers | {token}) in self.bindings:
                self.consumed.add(code)
                self.events.put(('press', self._key(code)))
                return None
        elif event_type == Quartz.kCGEventKeyUp and code in self.consumed:
            self.consumed.remove(code)
            self.events.put(('release', self._key(code)))
            return None
        return event

    @staticmethod
    def _key(code):
        return SimpleNamespace(name=ARROW_KEYS.get(code), vk=code, char=None)



class MacWindowControls:
    def __init__(self, window):
        self.window = window
        self.overlay_enabled = False

    @staticmethod
    def _on_main(callback):
        if threading.current_thread() is threading.main_thread():
            return callback()
        done, cancelled = threading.Event(), threading.Event()
        result = {}

        def run():
            try:
                if not cancelled.is_set():
                    result['value'] = callback()
            except Exception as error:
                result['error'] = error
            finally:
                done.set()

        callAfter(run)
        if not done.wait(5):
            cancelled.set()
            raise TimeoutError('The Mac window did not respond. Try again.')
        if 'error' in result:
            raise result['error']
        return result.get('value')

    @staticmethod
    def _pointer_screen():
        screens = list(AppKit.NSScreen.screens())
        if not screens:
            raise RuntimeError('No display is available')
        point = AppKit.NSEvent.mouseLocation()
        for index, screen in enumerate(screens, start=1):
            if AppKit.NSPointInRect(point, screen.frame()):
                return index, screen
        return 1, screens[0]

    def get_display_index(self):
        return self._on_main(lambda: self._pointer_screen()[0])

    def _place_overlay(self):
        _, screen = self._pointer_screen()
        rect = screen.visibleFrame()
        frame = overlay_frame((rect.origin.x, rect.origin.y, rect.size.width, rect.size.height))
        self.window.native.setFrame_display_(AppKit.NSMakeRect(*frame), True)

    def set_overlay_mode(self, enabled=True, show=True):
        if not enabled:
            raise RuntimeError('Aura is a permanent click-through overlay')

        def apply():
            native = self.window.native
            # These are applied first and remain in force even if placement fails.
            native.focus = False
            native.setIgnoresMouseEvents_(True)
            if self.overlay_enabled:
                return
            native.setStyleMask_(AppKit.NSWindowStyleMaskBorderless)
            native.setOpaque_(False)
            native.setBackgroundColor_(AppKit.NSColor.clearColor())
            native.setHasShadow_(False)
            native.setMinSize_(AppKit.NSMakeSize(200, 160))
            behavior = (AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                        | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
                        | AppKit.NSWindowCollectionBehaviorStationary
                        | AppKit.NSWindowCollectionBehaviorIgnoresCycle)
            behavior |= getattr(AppKit, 'NSWindowCollectionBehaviorCanJoinAllApplications', 0)
            native.setCollectionBehavior_(behavior)
            native.setLevel_(getattr(AppKit, 'NSStatusWindowLevel', NSFloatingWindowLevel))
            native.setHidesOnDeactivate_(False)
            native.setAlphaValue_(DEFAULT_OVERLAY_OPACITY)
            self._place_overlay()
            native.resignKeyWindow()
            if show:
                native.orderFrontRegardless()
            self.overlay_enabled = True
        self._on_main(apply)

    def summon(self):
        def show():
            if self.overlay_enabled:
                self._place_overlay()
            self.window.native.orderFrontRegardless()
        self._on_main(show)

    def reveal(self, opacity=DEFAULT_OVERLAY_OPACITY):
        """Explicit launch action: recover a hidden/faint window without focus."""
        def show():
            AppKit.NSApp.unhideWithoutActivation()
            native = self.window.native
            if self.overlay_enabled:
                self._place_overlay()
            if native.isMiniaturized():
                native.deminiaturize_(None)
            native.setLevel_(getattr(AppKit, 'NSStatusWindowLevel', NSFloatingWindowLevel))
            native.setAlphaValue_(opacity)
            native.setIgnoresMouseEvents_(True)
            native.orderFrontRegardless()
        self._on_main(show)

    def get_state(self):
        def read():
            native = self.window.native
            frame = native.frame()
            return {'visible': bool(native.isVisible()), 'on_active_space': bool(native.isOnActiveSpace()),
                    'opacity': float(native.alphaValue()), 'level': int(native.level()),
                    'frame': {'x': float(frame.origin.x), 'y': float(frame.origin.y),
                              'width': float(frame.size.width), 'height': float(frame.size.height)}}
        return self._on_main(read)

    def set_transparency(self, value):
        callAfter(self.window.native.setAlphaValue_, value)

    def set_always_on_top(self, enabled):
        overlay_level = getattr(AppKit, 'NSStatusWindowLevel', NSFloatingWindowLevel) if self.overlay_enabled else NSFloatingWindowLevel
        level = overlay_level if enabled else NSNormalWindowLevel
        callAfter(self.window.native.setLevel_, level)

    def set_ghost_mode(self, enabled):
        callAfter(self.window.native.setIgnoresMouseEvents_, enabled)

    def toggle_visibility(self):
        def toggle():
            native = self.window.native
            if native.isVisible():
                native.orderOut_(None)
            else:
                if self.overlay_enabled:
                    self._place_overlay()
                native.orderFrontRegardless()
        callAfter(toggle)

    def move(self, dx, dy):
        def move():
            native = self.window.native
            origin = native.frame().origin
            # Cocoa's vertical axis runs upward, opposite to the web/Win32 UI.
            native.setFrameOrigin_(NSMakePoint(origin.x + dx, origin.y - dy))
        callAfter(move)
