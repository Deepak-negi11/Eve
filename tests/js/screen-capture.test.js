import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { ScreenCaptureSession } from '../../web/js/screen-capture.js';

function track() {
    return { readyState: 'live', stop: mock.fn(function () { this.readyState = 'ended'; }),
        addEventListener: mock.fn() };
}
function stream(video = track()) {
    return { getTracks: () => [video], getVideoTracks: () => [video] };
}
function setup(getDisplayMedia, borrowed) {
    globalThis.window = { getScreenVideoTrack: () => borrowed };
    Object.defineProperty(globalThis, 'navigator', { configurable: true,
        value: { mediaDevices: { getDisplayMedia } } });
}

test('repeated screenshots reuse one display permission until session end', async () => {
    const shared = stream();
    const request = mock.fn(async () => shared);
    setup(request);
    const capture = new ScreenCaptureSession();
    const video = await capture.getTrack();
    assert.equal(await capture.getTrack(), video);
    assert.equal(await capture.getTrack(), video);
    assert.equal(request.mock.callCount(), 1);
    assert.equal(video.stop.mock.callCount(), 0);
    capture.release();
    assert.equal(video.stop.mock.callCount(), 1);
});

test('simultaneous requests share the pending permission picker', async () => {
    let grant;
    const request = mock.fn(() => new Promise(resolve => { grant = resolve; }));
    setup(request);
    const capture = new ScreenCaptureSession();
    const first = capture.getTrack();
    const second = capture.getTrack();
    grant(stream());
    assert.equal(await first, await second);
    assert.equal(request.mock.callCount(), 1);
    capture.release();
});

test('a borrowed audio display track is reused and never stopped by screenshots', async () => {
    const borrowed = track();
    const request = mock.fn(() => assert.fail('Do not request an additional permission'));
    setup(request, borrowed);
    const capture = new ScreenCaptureSession();
    assert.equal(await capture.getTrack(), borrowed);
    capture.release();
    assert.equal(borrowed.stop.mock.callCount(), 0);
});

test('stopped sharing permits a fresh selection on the next capture', async () => {
    const shared = [stream(), stream()];
    const request = mock.fn(async () => shared.shift());
    setup(request);
    const capture = new ScreenCaptureSession();
    const first = await capture.getTrack();
    first.readyState = 'ended';
    const second = await capture.getTrack();
    assert.notEqual(first, second);
    assert.equal(request.mock.callCount(), 2);
    capture.release();
});

test('ending a session while permission is pending closes a late stream', async () => {
    let grant;
    setup(() => new Promise(resolve => { grant = resolve; }));
    const capture = new ScreenCaptureSession();
    const pending = capture.getTrack();
    capture.release();
    const late = stream();
    grant(late);
    await assert.rejects(pending, /session ended/);
    assert.equal(late.getVideoTracks()[0].stop.mock.callCount(), 1);
    assert.equal(capture.stream, null);
});

test('denied browser permission can be retried explicitly', async () => {
    let attempts = 0;
    setup(async () => {
        if (!attempts++) throw new Error('Denied');
        return stream();
    });
    const capture = new ScreenCaptureSession();
    await assert.rejects(capture.getTrack(), /Denied/);
    assert.equal((await capture.getTrack()).readyState, 'live');
    capture.release();
});

test('frame disposal keeps display sharing alive for the next screenshot', async () => {
    const shared = stream();
    setup(async () => shared);
    const video = { readyState: 2, videoWidth: 1920, videoHeight: 1080,
        play: async () => {}, pause: mock.fn() };
    globalThis.document = { createElement: () => video };
    globalThis.MediaStream = class { constructor(tracks) { this.tracks = tracks; } };
    const capture = new ScreenCaptureSession();
    const frame = await capture.frame();
    assert.equal(frame.width, 1920);
    frame.dispose();
    assert.equal(video.srcObject, null);
    assert.equal(shared.getVideoTracks()[0].stop.mock.callCount(), 0);
    capture.release();
});
