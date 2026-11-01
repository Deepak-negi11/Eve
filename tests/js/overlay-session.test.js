import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { connectOverlaySession } from '../../web/js/overlay-session.js';

function fixture() {
    const state = { visionMode: {} };
    const stateManager = { updateState: update => Object.assign(state, update), getState: () => state };
    const capture = { setVisionConfig: mock.fn(), setProgrammingLanguages: mock.fn() };
    const config = { provider: { name: 'Codex (Local)', model: 'codex-default' },
        visionProvider: { name: 'Codex (Local)', model: 'codex-default' },
        context: { mode: 'screen_assistant' }, languages: [] };
    return { state, stateManager, capture, config };
}

test('direct startup connects and initializes before allowing captures', async () => {
    const f = fixture();
    const order = [];
    const socket = {
        connect: async () => { order.push('connect'); assert.equal(f.state.sessionReady, false); },
        startInterview: async () => { order.push('start'); assert.equal(f.state.sessionReady, false); }
    };
    await connectOverlaySession({ ...f, socket });
    assert.deepEqual(order, ['connect', 'start']);
    assert.equal(f.state.sessionReady, true);
    assert.equal(f.state.voiceEnabled, false);
    assert.equal(f.state.visionMode.isActive, true);
    assert.equal(f.state.selectedProvider.name, 'Codex (Local)');
    assert.equal(f.state.selectedVisionProvider.name, 'Codex (Local)');
});

test('failed Codex initialization leaves captures disabled without any setup view', async () => {
    const f = fixture();
    const socket = { connect: async () => {}, startInterview: async () => { throw new Error('Sign in to Codex'); } };
    await assert.rejects(connectOverlaySession({ ...f, socket }), /Sign in/);
    assert.equal(f.state.sessionReady, false);
});
