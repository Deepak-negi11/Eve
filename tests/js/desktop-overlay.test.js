import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { bindOverlayKeys } from '../../web/js/desktop-overlay.js';
import { formatShortcut } from '../../web/js/keyboard-shortcuts.js';
let keydown;
globalThis.window = {};
globalThis.document = { addEventListener: (name, handler) => { if (name === 'keydown') keydown = handler; } };
Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { platform: 'MacIntel' } });

test('focused keyboard fallback clears, exits and quits without duplicating native commands', () => {
    const actions = { isLive: () => true, clear: mock.fn(), end: mock.fn(), quit: mock.fn() };
    bindOverlayKeys(actions);
    const event = (key, code, shiftKey = false) => ({ altKey: true, key, code, shiftKey, preventDefault() {} });
    window.auraGlobalHotkeysActive = false;
    keydown(event('R', 'KeyR', true));
    keydown(event('Escape', 'Escape'));
    keydown(event('Q', 'KeyQ', true));
    assert.equal(actions.clear.mock.callCount(), 1);
    assert.equal(actions.end.mock.callCount(), 1);
    assert.equal(actions.quit.mock.callCount(), 1);
    window.auraGlobalHotkeysActive = true;
    keydown(event('Q', 'KeyQ', true));
    assert.equal(actions.quit.mock.callCount(), 1);
});

test('Mac reset labels reflect the new Shift shortcut; Windows retains Alt+R', () => {
    assert.equal(formatShortcut('Alt+R', true), 'Option (⌥)+Shift+R');
    assert.equal(formatShortcut('Alt+R', false), 'Alt+R');
});
