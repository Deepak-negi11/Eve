// Shared keyboard handling and labels for desktop and browser use.
export function isMac(navigatorInfo = globalThis.navigator) {
    return /Mac/i.test(navigatorInfo?.userAgentData?.platform || navigatorInfo?.platform || '');
}

export function shortcutKey(event, mac = isMac()) {
    // Option modifies event.key (and may produce a dead key) on macOS.
    if (mac && event.code) {
        if (/^Key[A-Z]$/.test(event.code)) return event.code.slice(3).toLowerCase();
        if (/^Digit[0-9]$/.test(event.code)) return event.code.slice(5);
        if (event.code === 'BracketLeft') return '[';
        if (event.code === 'BracketRight') return ']';
    }
    return event.key?.toLowerCase();
}

export function isAltShortcut(event) {
    return event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.isComposing;
}

export function isEditingTarget(target) {
    return Boolean(target?.isContentEditable || target?.closest?.('input, textarea, select, [contenteditable]:not([contenteditable="false"])'));
}

export function readingShortcut(event, mac = isMac()) {
    if (event.altKey || event.shiftKey || event.isComposing) return null;
    if (event.key === 'Home') return 'top';
    if (event.key === 'End') return 'bottom';
    if (mac && event.metaKey && !event.ctrlKey) {
        if (event.key === 'ArrowUp') return 'top';
        if (event.key === 'ArrowDown') return 'bottom';
    }
    return null;
}

export function formatShortcut(text, mac = isMac()) {
    if (!mac) return text;
    return text.replace(/\bAlt\+R\b/g, 'Alt+Shift+R')
        .replace(/\bAlt\+/g, 'Option (⌥)+')
        .replace(/\bCtrl\+/g, 'Command (⌘)+')
        .replace(/\bHome key\b/g, '⌘+↑ / Fn+←')
        .replace(/\bEnd key\b/g, '⌘+↓ / Fn+→');
}

export function updateShortcutLabels(root = document) {
    const macNote = root.querySelector('#mac-keyboard-note');
    if (macNote) macNote.hidden = !isMac();
    root.querySelectorAll('kbd, .config-hint, .hotkey-hint').forEach(element => {
        element.textContent = formatShortcut(element.textContent);
    });
    root.querySelectorAll('[title]').forEach(element => {
        element.title = formatShortcut(element.title);
    });
}
