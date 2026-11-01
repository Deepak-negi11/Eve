// Aura opens directly into its read-only overlay. All settings live locally.
import { StateManager } from './state-manager.js';
import { WebSocketHandler } from './websocket-handler.js';
import { loadConfig, applyConsoleGate } from './config.js';
import { bindOverlayKeys } from './desktop-overlay.js';
import { connectOverlaySession } from './overlay-session.js';
import { isMac, isAltShortcut, shortcutKey } from './keyboard-shortcuts.js';
import liveInterviewUI from './live-interview.js';
import screenshotService from './screenshot-service.js';
import muteManager from './mute-manager.js';

const stateManager = new StateManager();
const webSocketHandler = new WebSocketHandler(stateManager);
let starting = false;
let nativeStatus = null;
let lastStatus = 'Connecting to local Codex…';
let lastStatusError = false;
let permissionErrorMessage = null;

function setStatus(message, error = false) {
    lastStatus = message;
    lastStatusError = error;
    const notice = document.getElementById('overlay-status');
    if (!notice) return;
    const keyboardHelp = nativeStatus?.available && !nativeStatus.keyboard_ready
        ? ` Global shortcuts could not be registered. Restart Aura or check conflicting shortcuts. To quit now: Activity Monitor → Python${nativeStatus.process_id ? ` (PID ${nativeStatus.process_id})` : ''}.` : '';
    const conflicts = nativeStatus?.unavailable_shortcuts || [];
    const conflictHelp = conflicts.length ? ` Unavailable shortcuts: ${conflicts.map(key => key.replaceAll('<alt>', 'Option').replaceAll('<shift>', 'Shift').replace(/[<>]/g, '')).join(', ')}.` : '';
    const recordingHelp = nativeStatus?.screen_recording_ready === false ? ' Screen Recording access is needed before capturing screenshots.' : '';
    notice.textContent = message + keyboardHelp + conflictHelp + recordingHelp;
    notice.classList.toggle('error', error);
}

window.addEventListener('aura-keyboard-status', event => {
    nativeStatus = { ...(nativeStatus || {}), available: true, keyboard_ready: event.detail.ready,
        keyboard_backend: event.detail.backend, unavailable_shortcuts: event.detail.unavailable };
    setStatus(lastStatus, lastStatusError);
});
window.addEventListener('aura-notice', event => {
    if (event.detail.permissionDenied) {
        nativeStatus = { ...(nativeStatus || {}), screen_recording_ready: false };
        permissionErrorMessage = event.detail.message;
    }
    setStatus(event.detail.message, event.detail.error);
});

// Existing modules use this notification interface; it has no clickable UI.
window.presetManager = {
    showErrorNotification: message => screenshotService.showNotification('Aura', message, 'error'),
    updatePresetDisplay: preset => {
        const label = document.getElementById('overlay-provider');
        if (label) label.textContent = preset?.provider || 'Codex (Local)';
    },
    updateHealthStatus() {},
    showSwitchNotification: () => {},
};
window.stateManager = stateManager;
window.appState = stateManager.getState();
window.webSocketHandler = webSocketHandler;
window.sendSocketMessage = (type, payload) => webSocketHandler.sendMessage(type, payload);
window.setTransparency = level => liveInterviewUI.setTransparency(level);
window.switchPreset = key => webSocketHandler.switchPreset(key);
window.switchVisionModel = () => stateManager.switchVisionModel();
window.toggleVisionMode = () => stateManager.toggleVisionMode();
window.toggleMicMute = () => false; // Local overlay startup is screenshot-only.
window.toggleUniversalMute = () => muteManager.toggleUniversalMute();
window.getSystemStatus = () => stateManager.getSystemStatus();

async function hideOverlay() {
    await fetch('/api/overlay/hide', { method: 'POST' });
}
window.endInterview = hideOverlay; // The keyboard escape path never opens setup.

async function captureScreenshot() {
    if (!stateManager.getState().sessionReady) {
        screenshotService.showNotification('Codex is connecting', 'Wait for Ready, or use Option+O to retry.', 'error');
        return false;
    }
    screenshotService.insertQueueUI();
    const captured = await stateManager.captureScreenshot();
    if (captured) {
        // An actual successful capture supersedes a cached startup preflight
        // or a previous denial. Keep it quiet: reset only the existing footer.
        nativeStatus = { ...(nativeStatus || {}), screen_recording_ready: true };
        if (lastStatus === permissionErrorMessage) setStatus('Ready · Codex connected');
        else setStatus(lastStatus, lastStatusError);
        permissionErrorMessage = null;
    }
    return captured;
}
window.captureScreenshot = captureScreenshot;
window.processScreenshots = async () => {
    if (!stateManager.getState().sessionReady) return;
    if (screenshotService.isProcessing) { setStatus('Codex is still analyzing the current batch'); return false; }
    setStatus('Analyzing captured screenshots with Codex…');
    const success = await stateManager.processScreenshots();
    setStatus(success ? 'Ready · Batch analyzed in the same Codex chat' : 'Batch not sent or analysis failed · Screenshots kept for retry');
    return success;
};
window.resetScreenshotQueue = () => stateManager.resetScreenshotQueue();
window.summonAndCapture = async () => {
    const response = await fetch('/api/overlay/summon', { method: 'POST' });
    if (response.ok) return captureScreenshot();
    return false;
};

async function startOverlaySession() {
    if (starting) return;
    starting = true;
    stateManager.updateState({ sessionReady: false });
    setStatus('Connecting to local Codex…');
    try {
        webSocketHandler.disconnect();
        const response = await fetch('/api/overlay/startup');
        const config = await response.json();
        if (!response.ok) throw new Error(config.detail || 'Check overlay_config.json and restart Aura.');
        await connectOverlaySession({ stateManager, capture: screenshotService, socket: webSocketHandler, config });
        try { nativeStatus = await (await fetch('/api/overlay')).json(); } catch {}
        setStatus('Ready · Codex connected · Option+R to capture here');
        liveInterviewUI.showActivity('Ready for screenshots');
    } catch (error) {
        stateManager.updateState({ sessionReady: false });
        setStatus(`${error.message} Configure locally, then use Option+O to retry.`, true);
        liveInterviewUI.showActivity('Codex unavailable');
    } finally {
        starting = false;
    }
}
window.resetInterview = startOverlaySession;
window.newChat = () => {
    if (screenshotService.isProcessing || screenshotService.isCapturing) {
        setStatus('Wait for the current analysis before starting a new chat');
        return;
    }
    webSocketHandler.sendMessage('new_chat', {});
};
window.onAuraChatReset = () => {
    screenshotService.clearQueue();
    liveInterviewUI.clearConversation();
    setStatus('New Codex chat ready · Option+R to capture here');
};
webSocketHandler.onReconnected = async resumed => {
    try {
        if (!resumed) await webSocketHandler.startInterview();
        stateManager.updateState({ sessionReady: true });
        setStatus('Ready · Codex connection restored');
    } catch (error) {
        setStatus(error.message, true);
    }
};

window.addEventListener('DOMContentLoaded', async () => {
    liveInterviewUI.voiceEnabled = false;
    liveInterviewUI.init();
    liveInterviewUI.initialize();
    liveInterviewUI.showActivity('Connecting to local Codex…');

    bindOverlayKeys({ isLive: () => true, clear: window.resetScreenshotQueue,
        end: hideOverlay, quit: () => window.pywebview?.api?.quit?.() });
    try {
        await loadConfig();
        const response = await fetch('/api/overlay');
        nativeStatus = await response.json();
        applyConsoleGate();
        await startOverlaySession();
    } catch (error) {
        setStatus(error.message, true);
    }
});

// Focused browser fallback; native registration owns shortcuts in the Mac app.
document.addEventListener('keydown', event => {
    if (!isAltShortcut(event)) return;
    const key = shortcutKey(event);
    const actions = { s: captureScreenshot, p: window.processScreenshots,
        r: isMac() ? window.summonAndCapture : window.resetScreenshotQueue,
        o: startOverlaySession, n: window.newChat, z: hideOverlay,
        '1': () => window.setTransparency('transparent'),
        '2': () => window.setTransparency('semi'),
        '3': () => window.setTransparency('opaque') };
    if (!actions[key]) return;
    event.preventDefault();
    if (!event.repeat && !window.auraGlobalHotkeysActive) actions[key]();
});
