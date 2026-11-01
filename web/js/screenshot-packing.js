// Helpers for sending a screenshot queue to a vision model. Cerebras and Groq
// vision models reject a third image, so instead of shrinking the queue to 2
// we merge screenshots into grid images and still send every screenshot in
// one request. Pure functions, no DOM, so they can be unit tested under node.

// Header band above each tile that carries its "Screenshot N of M" label.
export const LABEL_HEIGHT_PX = 40;
// Space between tiles so the model sees separate captures, not one screen.
export const TILE_GAP_PX = 16;

// The backend caps one analysis, across all key retries, at VISION_TIMEOUT_S
// (75s, services/vision_service.py) or CodexClient.request_timeout (120s).
// Wait a little longer so the backend's own error, or its late answer,
// arrives before the UI reports a timeout.
export const VISION_TIMEOUT_MS = 80000;
export const CODEX_VISION_TIMEOUT_MS = 130000;

/** How long the UI waits for a vision answer from `provider`. */
export function visionTimeoutMs(provider) {
    return provider === 'Codex (Local)' ? CODEX_VISION_TIMEOUT_MS : VISION_TIMEOUT_MS;
}

/**
 * Split `count` screenshots into at most `maxImages` groups, in order, with
 * sizes as even as possible: (4, 2) -> [2, 2], (3, 2) -> [2, 1], (4, 1) -> [4].
 * When the model takes them all, every screenshot stays on its own: (3, 4) -> [1, 1, 1].
 */
export function groupSizes(count, maxImages) {
    if (count <= 0) return [];
    const slots = Math.max(1, Math.min(count, Math.floor(Number(maxImages)) || count));
    const base = Math.floor(count / slots);
    const extra = count % slots;
    return Array.from({ length: slots }, (_, i) => base + (i < extra ? 1 : 0));
}

/**
 * Choose the grid for `sizes` ([{width, height}, ...]) that loses the least
 * resolution once the merged image is capped at `maxEdge` on its long edge.
 * Two landscape screenshots stack vertically; four form a 2x2 grid.
 */
export function gridLayout(sizes, maxEdge) {
    const cellWidth = Math.max(...sizes.map(s => s.width));
    const cellHeight = Math.max(...sizes.map(s => s.height)) + LABEL_HEIGHT_PX;
    let best = null;
    for (let cols = 1; cols <= sizes.length; cols++) {
        const rows = Math.ceil(sizes.length / cols);
        const width = cols * cellWidth + (cols - 1) * TILE_GAP_PX;
        const height = rows * cellHeight + (rows - 1) * TILE_GAP_PX;
        const scale = Math.min(1, maxEdge / Math.max(width, height));
        // Ties go to fewer columns, which keeps reading order top to bottom.
        if (!best || scale > best.scale) {
            best = { cols, rows, cellWidth, cellHeight, width, height, scale };
        }
    }
    return best;
}
