import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
    isMac, shortcutKey, isAltShortcut, isEditingTarget, readingShortcut, formatShortcut
} from '../../web/js/keyboard-shortcuts.js';

test('detects desktop macOS in modern browsers and WKWebView', () => {
    assert.equal(isMac({ userAgentData: { platform: 'macOS' } }), true);
    assert.equal(isMac({ platform: 'MacIntel' }), true);
    assert.equal(isMac({ platform: 'Win32' }), false);
    assert.equal(isMac({}), false);
});

test('Option shortcuts use physical keys even for symbols and dead keys', () => {
    for (const [key, code, expected] of [
        ['œ', 'KeyQ', 'q'], ['Dead', 'KeyE', 'e'], ['¡', 'Digit1', '1'],
        ['“', 'BracketLeft', '['], ['‘', 'BracketRight', ']']
    ]) {
        assert.equal(shortcutKey({ key, code }, true), expected);
    }
    assert.equal(shortcutKey({ key: 'Q', code: 'KeyA' }, false), 'q');
    assert.equal(shortcutKey({ key: 'ArrowUp', code: 'ArrowUp' }, true), 'arrowup');
});

test('plain Option combinations exclude additional modifiers and IME composition', () => {
    assert.equal(isAltShortcut({ altKey: true }), true);
    for (const modifier of ['ctrlKey', 'metaKey', 'shiftKey', 'isComposing']) {
        assert.equal(isAltShortcut({ altKey: true, [modifier]: true }), false);
    }
});

test('Mac Command arrows and Fn-generated Home/End provide reading navigation', () => {
    assert.equal(readingShortcut({ key: 'ArrowUp', metaKey: true }, true), 'top');
    assert.equal(readingShortcut({ key: 'ArrowDown', metaKey: true }, true), 'bottom');
    assert.equal(readingShortcut({ key: 'Home' }, true), 'top');
    assert.equal(readingShortcut({ key: 'End' }, true), 'bottom');
    assert.equal(readingShortcut({ key: 'ArrowUp', metaKey: true }, false), null);
    assert.equal(readingShortcut({ key: 'ArrowUp', altKey: true }, true), null);
    assert.equal(readingShortcut({ key: 'ArrowUp', metaKey: true, shiftKey: true }, true), null);
});

test('editing controls and contenteditable descendants keep their native shortcuts', () => {
    assert.equal(isEditingTarget({ isContentEditable: true }), true);
    assert.equal(isEditingTarget({ closest: () => ({ tagName: 'INPUT' }) }), true);
    assert.equal(isEditingTarget({ closest: () => null }), false);
});

test('Mac labels include Option, Command, and compact-keyboard navigation', () => {
    assert.equal(formatShortcut('Alt+Q | Ctrl+J | End key | Home key', true),
        'Option (⌥)+Q | Command (⌘)+J | ⌘+↓ / Fn+→ | ⌘+↑ / Fn+←');
    assert.equal(formatShortcut('Alt+Q | End key', false), 'Alt+Q | End key');
    const formatted = formatShortcut('Alt+Q', true);
    assert.equal(formatShortcut(formatted, true), formatted);
});

test('opacity handler recognizes Option brackets and avoids native duplicate actions', async () => {
    globalThis.window = {};
    globalThis.document = { addEventListener() {} };
    Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { platform: 'MacIntel' } });
    const { default: manager } = await import('../../web/js/hotkeys.js');
    let decreases = 0;
    let changes = 0;
    let prevented = 0;
    manager.decreaseTransparency = () => { decreases++; };
    window.setTransparency = () => { changes++; };
    const event = { altKey: true, key: '“', code: 'BracketLeft', preventDefault() { prevented++; } };
    manager.handleKeyDown(event);
    assert.equal(decreases, 1);
    assert.equal(prevented, 1);
    manager.handleKeyDown({ ...event, metaKey: true });
    assert.equal(decreases, 1);
    manager.handleKeyDown({ ...event, key: '¡', code: 'Digit1' });
    assert.equal(changes, 1);
    window.auraGlobalHotkeysActive = true;
    manager.handleKeyDown({ ...event, key: '¡', code: 'Digit1' });
    assert.equal(changes, 1);
    manager.handleKeyDown({ ...event, target: { isContentEditable: true } });
    assert.equal(decreases, 1);
    manager.setEnabled(false);
    manager.handleKeyDown(event);
    assert.equal(decreases, 1);
});
