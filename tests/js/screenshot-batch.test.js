import { test, mock } from 'node:test';
import assert from 'node:assert/strict';

globalThis.window = {};
globalThis.document = { getElementById: () => null, querySelector: () => null,
    createElement: () => ({ style: {}, classList: { add() {}, remove() {} } }), head: { appendChild() {} } };
const { default: singleton } = await import('../../web/js/screenshot-service.js');

function service(count = 4) {
    const s = Object.create(Object.getPrototypeOf(singleton));
    Object.assign(s, { maxScreenshots: 4, imagesPerRequest: 4, isCapturing: false, isProcessing: false,
        screenshotQueue: Array.from({ length: count }, (_, i) => ({ id: i, dataUrl: `image-${i}` })),
        visionConfig: { provider: 'Codex (Local)', model: 'codex-default' }, programmingLanguages: [],
        showNotification: mock.fn(), updateQueueUI: mock.fn() });
    return s;
}

test('overlay capture feedback stays silent and errors use the existing footer event', () => {
    const previousBody = document.body;
    const previousDispatch = window.dispatchEvent;
    const previousEvent = globalThis.CustomEvent;
    const appendChild = mock.fn();
    const events = [];
    document.body = { classList: { contains: name => name === 'keyboard-overlay' }, appendChild };
    window.dispatchEvent = event => events.push(event);
    globalThis.CustomEvent = class { constructor(type, options) { this.type = type; this.detail = options.detail; } };
    try {
        const s = service(0);
        const prototype = Object.getPrototypeOf(singleton);
        prototype.showNotification.call(s, 'Screenshot captured', 'Added to queue', 'success');
        prototype.showNotification.call(s, 'Queue cleared', 'Ready', 'warning');
        prototype.showVisionModeIndicator.call(s);
        prototype.insertQueueUI.call(s);
        assert.equal(appendChild.mock.callCount(), 0);
        assert.equal(events.length, 0);
        prototype.showNotification.call(s, 'Capture failed', 'Retry this capture', 'error');
        assert.equal(appendChild.mock.callCount(), 0);
        assert.deepEqual(events.map(event => ({ type: event.type, ...event.detail })), [
            { type: 'aura-notice', message: 'Capture failed: Retry this capture', error: true }
        ]);
    } finally {
        document.body = previousBody;
        window.dispatchEvent = previousDispatch;
        globalThis.CustomEvent = previousEvent;
    }
});

test('four capture presses fill the queue; Analyze sends one four-image batch', async () => {
    const s = service(0);
    s.captureSession = { frame: mock.fn(async () => ({ source: {}, width: 100, height: 100, dispose() {} })) };
    s.drawScaled = () => ({});
    s.queueCanvas = async () => { const id = s.screenshotQueue.length; s.screenshotQueue.push({ id, dataUrl: `image-${id}` }); return true; };
    for (let i = 0; i < 4; i++) assert.equal(await s.captureScreenshot(), true);
    assert.equal(await s.captureScreenshot(), false);
    assert.equal(s.captureSession.frame.mock.callCount(), 4);
    s.sendToVisionAI = mock.fn(async images => ({ success: true }));
    assert.equal(await s.processQueue(), true);
    assert.equal(s.sendToVisionAI.mock.callCount(), 1);
    assert.deepEqual(s.sendToVisionAI.mock.calls[0].arguments[0], ['image-0', 'image-1', 'image-2', 'image-3']);
    assert.equal(s.screenshotQueue.length, 0);
});

test('duplicate Analyze is blocked and new captures survive the in-flight batch', async () => {
    const s = service(2);
    let finish;
    s.sendToVisionAI = mock.fn(() => new Promise(resolve => { finish = resolve; }));
    const first = s.processQueue();
    await Promise.resolve();
    assert.equal(await s.processQueue(), false);
    s.screenshotQueue.push({ id: 99, dataUrl: 'next-batch' });
    finish({ success: true });
    assert.equal(await first, true);
    assert.deepEqual(s.screenshotQueue.map(image => image.id), [99]);
    assert.equal(s.sendToVisionAI.mock.callCount(), 1);
});

test('failed analysis preserves the entire batch for retry', async () => {
    const s = service();
    s.sendToVisionAI = async () => ({ success: false, error: 'offline' });
    assert.equal(await s.processQueue(), false);
    assert.equal(s.screenshotQueue.length, 4);
    assert.equal(s.isProcessing, false);
});

test('the response resolver exists before a fast four-image request is sent', async () => {
    const s = service();
    window.sendSocketMessage = mock.fn((type, payload) => {
        assert.equal(type, 'vision_analysis');
        assert.equal(payload.screenshots.length, 4);
        assert.equal(payload.request_id, window.visionAnalysisRequestId);
        window.visionAnalysisResolver({ success: true, request_id: payload.request_id });
    });
    assert.equal((await s.sendToVisionAI(['a', 'b', 'c', 'd'])).success, true);
    assert.equal(window.visionAnalysisResolver, null);
    assert.equal(window.visionAnalysisRequestId, null);
});
