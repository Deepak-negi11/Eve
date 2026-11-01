import { test } from 'node:test';
import assert from 'node:assert/strict';
import { LiveControls } from '../../web/js/live-controls.js';

test('all three opacity commands send the matching native preset request', async () => {
    globalThis.window = {};
    const requests = [];
    globalThis.fetch = async (url, options) => {
        requests.push([url, options.method]);
        return { json: async () => ({ success: true }) };
    };
    new LiveControls();
    assert.equal(await window.setInterviewMode(), true);
    assert.equal(await window.setSemiTransparentMode(), true);
    assert.equal(await window.setOpaqueMode(), true);
    assert.deepEqual(requests, [
        ['/api/transparency/presets/transparent', 'POST'],
        ['/api/transparency/presets/semi-transparent', 'POST'],
        ['/api/transparency/presets/opaque', 'POST']
    ]);
});
