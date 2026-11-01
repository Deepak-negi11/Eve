import { test, mock } from 'node:test';
import assert from 'node:assert/strict';

globalThis.window = { location: { host: '127.0.0.1:8002', protocol: 'http:' } };
globalThis.document = { getElementById: () => null };
globalThis.WebSocket = { OPEN: 1 };
const { WebSocketHandler } = await import('../../web/js/websocket-handler.js');

function fixture() {
    const state = { voiceEnabled: false, selectedProvider: { name: 'Codex (Local)', model: 'codex-default' },
        selectedVisionProvider: { name: 'Codex (Local)', model: 'codex-default' },
        selectedSecondaryProvider: {}, selectedSecondaryVisionProvider: {},
        onboardingData: { mode: 'screen_assistant' }, selectedLanguages: [], sessionReady: false };
    const manager = { getState: () => state, updateState: update => Object.assign(state, update), setSocket() {} };
    const handler = new WebSocketHandler(manager);
    handler.socket = { readyState: 1, send: mock.fn(), close: mock.fn() };
    return { handler, state };
}

test('Codex startup waits for a healthy backend acknowledgment', async () => {
    const { handler } = fixture();
    const pending = handler.startInterview();
    assert.ok(handler.pendingStartup);
    const payload = JSON.parse(handler.socket.send.mock.calls[0].arguments[0]).payload;
    assert.equal(payload.voiceEnabled, false);
    assert.equal(payload.aiProvider.provider, 'Codex (Local)');
    assert.equal(payload.visionProvider.provider, 'Codex (Local)');
    handler.handlePresetInitialized({ health_status: { primary: true }, current_preset: {}, available_presets: [] });
    await pending;
    assert.equal(handler.pendingStartup, null);
});

test('a failed local login is reported without declaring the overlay ready', async () => {
    const { handler } = fixture();
    const pending = handler.startInterview();
    handler.handlePresetInitialized({ health_status: { primary: false }, current_preset: {}, available_presets: [] });
    await assert.rejects(pending, /Sign in/);
});

test('closing an older socket cannot disrupt the current session', () => {
    const { handler, state } = fixture();
    state.sessionReady = true;
    handler.handleReconnect = mock.fn();
    handler.onClose({ target: {} });
    assert.equal(state.sessionReady, true);
    handler.handleReconnect.mock.callCount() === 0 || assert.fail('Old socket triggered reconnect');
    handler.onClose({ target: handler.socket });
    assert.equal(state.sessionReady, false);
    assert.equal(handler.handleReconnect.mock.callCount(), 1);
});

test('retry cancels a pending startup cleanly', async () => {
    const { handler } = fixture();
    const pending = handler.startInterview();
    handler.disconnect();
    await assert.rejects(pending, /stopped/);
    assert.equal(handler.pendingStartup, null);
});


test('a late response from an older screenshot batch cannot resolve the next one', () => {
    const { handler } = fixture();
    const resolve = mock.fn();
    window.visionAnalysisRequestId = 'current';
    window.visionAnalysisResolver = resolve;
    handler.handleVisionAnalysisResult({ request_id: 'old', success: true, analysis: 'stale' });
    assert.equal(resolve.mock.callCount(), 0);
    assert.equal(window.visionAnalysisRequestId, 'current');
    window.visionAnalysisRequestId = null;
    window.visionAnalysisResolver = null;
});
