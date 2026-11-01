import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { groupSizes, gridLayout, visionTimeoutMs, LABEL_HEIGHT_PX, TILE_GAP_PX } from '../../web/js/screenshot-packing.js';

const FULL_HD = { width: 1920, height: 1080 };

test('four screenshots fit a two-image model as two pairs', () => {
    assert.deepEqual(groupSizes(4, 2), [2, 2]);
    assert.deepEqual(groupSizes(3, 2), [2, 1]);
});

test('a one-image model gets every screenshot in a single image', () => {
    assert.deepEqual(groupSizes(4, 1), [4]);
});

test('screenshots stay separate when the model accepts them all', () => {
    assert.deepEqual(groupSizes(3, 4), [1, 1, 1]);
    assert.deepEqual(groupSizes(4, 4), [1, 1, 1, 1]);
});

test('a missing limit and an empty queue are handled', () => {
    assert.deepEqual(groupSizes(2, undefined), [1, 1]);
    assert.deepEqual(groupSizes(0, 2), []);
});

test('two landscape screenshots stack vertically at full size', () => {
    const layout = gridLayout([FULL_HD, FULL_HD], 2560);
    assert.equal(layout.cols, 1);
    assert.equal(layout.rows, 2);
    assert.equal(layout.height, 2 * (1080 + LABEL_HEIGHT_PX) + TILE_GAP_PX);
    assert.equal(layout.scale, 1);
});

test('four landscape screenshots form a 2x2 grid within the edge cap', () => {
    const layout = gridLayout([FULL_HD, FULL_HD, FULL_HD, FULL_HD], 2560);
    assert.equal(layout.cols, 2);
    assert.equal(layout.rows, 2);
    assert.ok(Math.max(layout.width, layout.height) * layout.scale <= 2560);
});

// Read the backend limits from source so the two sides cannot drift apart.
function backendSeconds(file, pattern) {
    const source = readFileSync(new URL(`../../${file}`, import.meta.url), 'utf8');
    return Number(source.match(pattern)[1]);
}

test('the UI outlasts the backend vision budget for every provider', () => {
    const apiBudgetMs = backendSeconds('services/vision_service.py', /^VISION_TIMEOUT_S = ([\d.]+)/m) * 1000;
    const codexBudgetMs = backendSeconds('services/codex_client.py', /request_timeout = ([\d.]+)/) * 1000;
    assert.ok(visionTimeoutMs('Cerebras') > apiBudgetMs);
    assert.ok(visionTimeoutMs(undefined) > apiBudgetMs);
    assert.ok(visionTimeoutMs('Codex (Local)') > codexBudgetMs);
});
