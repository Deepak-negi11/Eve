"""Match desktop shortcuts independently of Option-generated text on macOS."""

# The one global chord that summons the overlay, shared by the in-app binding
# (window_manager) and the standalone launch agent (scripts/aura_hotkey).
REVEAL_SHORTCUT = '<ctrl>+<alt>+<cmd>+a'
REVEAL_SHORTCUT_LABEL = 'Control+Option+Command+A'

# macOS virtual key codes identify physical keys, matching KeyboardEvent.code
# in the web UI. In particular, Option+E may arrive as a dead key with no char.
MAC_KEY_CODES = {
    0: 'a', 1: 's', 2: 'd', 3: 'f', 4: 'h', 5: 'g', 6: 'z',
    7: 'x', 8: 'c', 9: 'v', 11: 'b', 12: 'q', 13: 'w',
    14: 'e', 15: 'r', 16: 'y', 17: 't', 18: '1', 19: '2',
    20: '3', 21: '4', 22: '6', 23: '5', 25: '9', 26: '7',
    28: '8', 29: '0', 30: ']', 31: 'o', 32: 'u', 33: '[',
    34: 'i', 35: 'p', 37: 'l', 38: 'j', 40: 'k', 45: 'n', 46: 'm',
    53: 'esc',
}


def shortcut_key(key, is_macos=False):
    """Return a stable token for a pynput Key/KeyCode, or None if unknown."""
    name = getattr(key, 'name', None)
    if name:
        for modifier in ('alt', 'ctrl', 'cmd', 'shift'):
            if name in (modifier, modifier + '_l', modifier + '_r'):
                return modifier
        return name
    if is_macos and getattr(key, 'vk', None) in MAC_KEY_CODES:
        return MAC_KEY_CODES[key.vk]
    char = getattr(key, 'char', None)
    return char.lower() if char else None


class ShortcutDispatcher:
    """Dispatch exact combinations once per press, ignoring OS key repeat."""

    def __init__(self, bindings, is_macos=False, on_release=None):
        self.bindings = {
            frozenset(part.strip('<>') for part in combo.split('+')): callback
            for combo, callback in bindings.items()
        }
        self.is_macos = is_macos
        self.on_release = on_release
        self.pressed = set()

    def press(self, key):
        token = shortcut_key(key, self.is_macos)
        if token is None or token in self.pressed:
            return
        self.pressed.add(token)
        callback = self.bindings.get(frozenset(self.pressed))
        if callback:
            # Do not return the callback result: pynput stops on False.
            callback()

    def release(self, key):
        token = shortcut_key(key, self.is_macos)
        self.pressed.discard(token)
        if self.on_release:
            self.on_release(token)
