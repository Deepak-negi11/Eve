"""Registered global Mac shortcuts; no general keyboard monitoring permission.

The signatures/constants follow Apple's installed HIToolbox CarbonEvents and
CarbonEventsCore headers. All registration and cleanup runs on Cocoa's main
thread. Only the explicitly registered chords produce callbacks.
"""

import ctypes as C
import ctypes.util
from core.keyboard_shortcuts import MAC_KEY_CODES


class HotKeyID(C.Structure):
    _fields_ = [('signature', C.c_uint32), ('identifier', C.c_uint32)]


class EventType(C.Structure):
    _fields_ = [('event_class', C.c_uint32), ('kind', C.c_uint32)]


SIGNATURE = int.from_bytes(b'AURA', 'big')
KEYBOARD = int.from_bytes(b'keyb', 'big')
DIRECT_OBJECT = int.from_bytes(b'----', 'big')
HOTKEY_TYPE = int.from_bytes(b'hkid', 'big')
CALLBACK = C.CFUNCTYPE(C.c_int32, C.c_void_p, C.c_void_p, C.c_void_p)
CODES = {name: code for code, name in MAC_KEY_CODES.items()} | {'left': 123, 'right': 124, 'down': 125, 'up': 126}
MODIFIERS = {'alt': 1 << 11, 'shift': 1 << 9, 'ctrl': 1 << 12, 'cmd': 1 << 8}


class CarbonHotKeys:
    def __init__(self, bindings, dispatch, api=None, required_bindings=None):
        self.bindings = list(bindings)
        self.required_bindings = list(required_bindings) if required_bindings is not None else ['<alt>+<shift>+q']
        self.dispatch = dispatch
        self.api = api
        self.handler = C.c_void_p()
        self.references = []
        self.chords = {}
        self.active = set()
        self.failures = []
        self.callback = CALLBACK(self._event)

    def _configure_api(self):
        if self.api is None:
            self.api = C.CDLL(C.util.find_library('Carbon'))
        signatures = {
            'GetEventDispatcherTarget': ([], C.c_void_p),
            'InstallEventHandler': ([C.c_void_p, CALLBACK, C.c_uint32, C.POINTER(EventType), C.c_void_p, C.POINTER(C.c_void_p)], C.c_int32),
            'RegisterEventHotKey': ([C.c_uint32, C.c_uint32, HotKeyID, C.c_void_p, C.c_uint32, C.POINTER(C.c_void_p)], C.c_int32),
            'UnregisterEventHotKey': ([C.c_void_p], C.c_int32),
            'RemoveEventHandler': ([C.c_void_p], C.c_int32),
            'GetEventParameter': ([C.c_void_p, C.c_uint32, C.c_uint32, C.c_void_p, C.c_uint32, C.c_void_p, C.c_void_p], C.c_int32),
            'GetEventKind': ([C.c_void_p], C.c_uint32),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.api, name)
            function.argtypes, function.restype = args, result

    def install(self):
        self._configure_api()
        target = self.api.GetEventDispatcherTarget()
        events = (EventType * 2)(EventType(KEYBOARD, 5), EventType(KEYBOARD, 6))
        status = self.api.InstallEventHandler(target, self.callback, 2, events, None, C.byref(self.handler))
        if status != 0:
            self.failures = list(self.bindings)
            return False
        for identifier, binding in enumerate(self.bindings, start=1):
            tokens = frozenset(part.strip('<>') for part in binding.split('+'))
            keys = tokens - MODIFIERS.keys()
            if len(keys) != 1 or next(iter(keys)) not in CODES:
                self.failures.append(binding)
                continue
            code = CODES[next(iter(keys))]
            flags = sum(value for name, value in MODIFIERS.items() if name in tokens)
            reference = C.c_void_p()
            status = self.api.RegisterEventHotKey(code, flags, HotKeyID(SIGNATURE, identifier), target, 1, C.byref(reference))
            if status == 0 and reference.value:
                self.references.append(reference)
                self.chords[identifier] = (tokens, code)
            else:
                self.failures.append(binding)
        # The overlay requires Quit; the separate launcher requires its start key.
        required = {frozenset(part.strip('<>') for part in binding.split('+')) for binding in self.required_bindings}
        registered = {tokens for tokens, _ in self.chords.values()}
        if not required.issubset(registered):
            self.close()
            return False
        return True

    def _event(self, handler, event, user_data):
        try:
            identity = HotKeyID()
            status = self.api.GetEventParameter(event, DIRECT_OBJECT, HOTKEY_TYPE, None, C.sizeof(identity), None, C.byref(identity))
            if status != 0 or identity.signature != SIGNATURE or identity.identifier not in self.chords:
                return -9874  # eventNotHandledErr
            kind = self.api.GetEventKind(event)
            tokens, code = self.chords[identity.identifier]
            if kind == 5 and identity.identifier not in self.active:
                self.active.add(identity.identifier)
                self.dispatch(tokens, code, True)
            elif kind == 6 and identity.identifier in self.active:
                self.active.remove(identity.identifier)
                self.dispatch(tokens, code, False)
            return 0
        except Exception:
            return -9874

    def close(self):
        if self.api is None:
            return
        for reference in self.references:
            self.api.UnregisterEventHotKey(reference)
        self.references.clear()
        self.chords.clear()
        self.active.clear()
        if self.handler.value:
            self.api.RemoveEventHandler(self.handler)
            self.handler = C.c_void_p()
