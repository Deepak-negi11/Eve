import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

// Load the real entrypoint with only its module collaborators replaced. No
// native screenshot, privacy prompt, or Codex request runs during these checks.
const source = readFileSync(new URL('../../web/js/main.js', import.meta.url), 'utf8')
    .replace(/^import .*;\n/gm, '');

function fixture(captured) {
    const events = new Map();
    const state = { sessionReady: true };
    const notice = { textContent: '', classList: { toggle: mock.fn() } };
    const manager = { getState: () => state, captureScreenshot: async () => captured };
    const window = { addEventListener: (name, callback) => events.set(name, callback) };
    const context = vm.createContext({
        window,
        document: { getElementById: id => id === 'overlay-status' ? notice : null, addEventListener() {} },
        StateManager: function () { return manager; },
        WebSocketHandler: function () { return {}; },
        screenshotService: { insertQueueUI: mock.fn() },
        liveInterviewUI: {}, muteManager: {}, console,
    });
    new vm.Script(source).runInContext(context);
    events.get('aura-notice')({ detail: { message: 'Screen access denied', error: true, permissionDenied: true } });
    return { window, notice, events };
}

test('successful retry clears both the prior denial and cached permission warning quietly', async () => {
    const { window, notice } = fixture(true);
    assert.match(notice.textContent, /Screen access denied/);
    assert.match(notice.textContent, /Screen Recording access is needed/);
    assert.equal(await window.captureScreenshot(), true);
    assert.equal(notice.textContent, 'Ready · Codex connected');
    assert.equal(notice.classList.toggle.mock.calls.at(-1).arguments[0], 'error');
    assert.equal(notice.classList.toggle.mock.calls.at(-1).arguments[1], false);
});

test('failed capture never conceals a real macOS permission denial', async () => {
    const { window, notice } = fixture(false);
    assert.equal(await window.captureScreenshot(), false);
    assert.match(notice.textContent, /Screen access denied/);
    assert.match(notice.textContent, /Screen Recording access is needed/);
    assert.equal(notice.classList.toggle.mock.calls.at(-1).arguments[0], 'error');
    assert.equal(notice.classList.toggle.mock.calls.at(-1).arguments[1], true);
});

test('capturing another image does not overwrite an analysis already in progress', async () => {
    const { window, notice } = fixture(true);
    let finish;
    window.stateManager.processScreenshots = () => new Promise(resolve => { finish = resolve; });
    const analysis = window.processScreenshots();
    assert.match(notice.textContent, /Analyzing/);
    await window.captureScreenshot();
    assert.match(notice.textContent, /Analyzing/);
    assert.doesNotMatch(notice.textContent, /Screen Recording access is needed/);
    finish(true);
    await analysis;
});
