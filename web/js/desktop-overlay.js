import { isMac, shortcutKey } from './keyboard-shortcuts.js';

// Native shortcuts remain authoritative. These fallbacks handle focused browser
// previews without dispatching the same action a second time.
export function bindOverlayKeys(actions) {
    document.addEventListener('keydown', event => {
        if (!isMac() || !event.altKey || event.ctrlKey || event.metaKey || event.isComposing) return;
        const key = shortcutKey(event);
        const action = event.shiftKey && key === 'q' ? actions.quit
            : actions.isLive() && event.shiftKey && key === 'r' ? actions.clear
            : actions.isLive() && !event.shiftKey && key === 'escape' ? actions.end : null;
        if (!action) return;
        event.preventDefault();
        if (!event.repeat && !window.auraGlobalHotkeysActive) action();
    });
}
