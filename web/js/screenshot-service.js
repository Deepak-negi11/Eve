import { formatShortcut } from './keyboard-shortcuts.js';
import { appConfig } from './config.js';
import { ScreenCaptureSession } from './screen-capture.js';
import { groupSizes, gridLayout, visionTimeoutMs, LABEL_HEIGHT_PX, TILE_GAP_PX } from './screenshot-packing.js';

// Screenshot Service for Vision AI Processing
// Handles screen capture, queue management, and vision model integration

// Longest edge a capture is allowed to keep, in pixels. Chosen so that 1080p
// and 1440p displays are never touched and only larger or multi-monitor
// captures are scaled down. Raise it if you work on a 4K display and find
// small text being missed; lower it to shrink payloads further.
const MAX_CAPTURE_EDGE_PX = 2560;

// Screenshots the queue holds, whatever the vision model. Models that take
// fewer images per request get them merged into grids at Alt+P.
const DEFAULT_MAX_SCREENSHOTS = 4;

class ScreenshotService {
    constructor() {
        this.screenshotQueue = [];
        this.maxScreenshots = DEFAULT_MAX_SCREENSHOTS;
        this.imagesPerRequest = DEFAULT_MAX_SCREENSHOTS;
        this.isCapturing = false;
        this.isProcessing = false;
        this.captureSession = new ScreenCaptureSession();
        this.visionConfig = null;
        this.programmingLanguages = [];
        
        window.addEventListener?.('pagehide', () => this.releaseCapture());
        this.setupUI();
        this.setupStyles();
        console.log('📸 ScreenshotService initialized');
    }
    
    setupUI() {
        // Create screenshot queue UI element
        const queueContainer = document.createElement('div');
        queueContainer.id = 'screenshot-queue';
        queueContainer.className = 'screenshot-queue hidden';
        queueContainer.innerHTML = `
            <div class="queue-header">
                <span class="queue-title">📸 Screenshots Queue</span>
                <div class="queue-controls">
                    <button id="clear-queue-btn" class="queue-btn clear">Clear All</button>
                    <button id="process-queue-btn" class="queue-btn process" disabled>Process (0)</button>
                </div>
            </div>
            <div class="queue-grid" id="queue-grid">
                <!-- Screenshots will be added here -->
            </div>
        `;
        
        // Store reference for later insertion
        this.queueElement = queueContainer;
        
        // Setup event listeners
        this.setupQueueEventListeners();
    }
    
    setupQueueEventListeners() {
        // Will be set up after DOM insertion
    }
    
    insertQueueUI() {
        if (document.body?.classList.contains('keyboard-overlay')) return;
        const liveView = document.getElementById('live-view');
        if (liveView && this.queueElement && !document.getElementById('screenshot-queue')) {
            const interviewContent = liveView.querySelector('.interview-content');
            if (interviewContent) {
                interviewContent.appendChild(this.queueElement);
                
                // Setup event listeners now that elements are in DOM
                document.getElementById('clear-queue-btn')?.addEventListener('click', () => {
                    this.clearQueue();
                });
                
                document.getElementById('process-queue-btn')?.addEventListener('click', () => {
                    this.processQueue();
                });
                
                console.log('✅ Screenshot queue UI added to live view');
            }
        }
    }
    
    setupStyles() {
        if (!document.getElementById('screenshot-service-styles')) {
            const style = document.createElement('style');
            style.id = 'screenshot-service-styles';
            style.textContent = `
                .screenshot-queue {
                    position: absolute;
                    top: 10px;
                    right: 10px;
                    width: 320px;
                    background: rgba(0, 0, 0, 0.95);
                    border: 1px solid #333;
                    border-radius: 8px;
                    backdrop-filter: blur(15px);
                    z-index: 1000;
                    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
                    transition: all 0.3s ease;
                }
                
                .screenshot-queue.hidden {
                    opacity: 0;
                    pointer-events: none;
                    transform: translateY(-10px);
                }
                
                .queue-header {
                    display: flex;
                    justify-content: space-between;
                    align-items: center;
                    padding: 12px;
                    border-bottom: 1px solid rgba(255, 255, 255, 0.1);
                }
                
                .queue-title {
                    font-size: 12px;
                    font-weight: 600;
                    color: #ffffff;
                }
                
                .queue-controls {
                    display: flex;
                    gap: 6px;
                }
                
                .queue-btn {
                    padding: 4px 8px;
                    font-size: 10px;
                    border: 1px solid #333;
                    border-radius: 4px;
                    background: rgba(255, 255, 255, 0.1);
                    color: #ffffff;
                    cursor: pointer;
                    transition: all 0.2s ease;
                }
                
                .queue-btn:hover:not(:disabled) {
                    background: rgba(255, 255, 255, 0.2);
                    border-color: #555;
                }
                
                .queue-btn:disabled {
                    opacity: 0.5;
                    cursor: not-allowed;
                }
                
                .queue-btn.clear {
                    border-color: #f56565;
                    color: #f56565;
                }
                
                .queue-btn.clear:hover:not(:disabled) {
                    background: rgba(245, 101, 101, 0.2);
                }
                
                .queue-btn.process {
                    border-color: #48bb78;
                    color: #48bb78;
                }
                
                .queue-btn.process:hover:not(:disabled) {
                    background: rgba(72, 187, 120, 0.2);
                }
                
                .queue-grid {
                    display: grid;
                    grid-template-columns: 1fr 1fr;
                    gap: 8px;
                    padding: 12px;
                    max-height: 240px;
                    overflow-y: auto;
                }
                
                .screenshot-item {
                    position: relative;
                    border-radius: 4px;
                    overflow: hidden;
                    border: 1px solid rgba(255, 255, 255, 0.2);
                    background: rgba(255, 255, 255, 0.05);
                }
                
                .screenshot-image {
                    width: 100%;
                    height: 80px;
                    object-fit: cover;
                    display: block;
                }
                
                .screenshot-info {
                    padding: 6px;
                    font-size: 9px;
                    color: #a0aec0;
                    text-align: center;
                }
                
                .screenshot-remove {
                    position: absolute;
                    top: 4px;
                    right: 4px;
                    width: 16px;
                    height: 16px;
                    background: rgba(245, 101, 101, 0.9);
                    border: none;
                    border-radius: 50%;
                    color: white;
                    font-size: 10px;
                    cursor: pointer;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    transition: all 0.2s ease;
                }
                
                .screenshot-remove:hover {
                    background: #f56565;
                    transform: scale(1.1);
                }
                
                .vision-mode-indicator {
                    position: fixed;
                    top: 50%;
                    left: 50%;
                    transform: translate(-50%, -50%);
                    background: rgba(0, 0, 0, 0.9);
                    color: white;
                    padding: 20px 30px;
                    border-radius: 8px;
                    border: 2px solid #6366f1;
                    backdrop-filter: blur(15px);
                    z-index: 10000;
                    text-align: center;
                    animation: fadeInScale 0.3s ease-out;
                }
                
                .vision-mode-content h3 {
                    margin: 0 0 10px 0;
                    color: #6366f1;
                    font-size: 18px;
                }
                
                .vision-mode-content p {
                    margin: 0 0 15px 0;
                    color: #a0aec0;
                    font-size: 14px;
                }
                
                .vision-hotkeys {
                    display: flex;
                    gap: 15px;
                    justify-content: center;
                }
                
                .vision-hotkey {
                    display: flex;
                    flex-direction: column;
                    align-items: center;
                    gap: 5px;
                }
                
                .vision-hotkey kbd {
                    background: #6366f1;
                    color: white;
                    padding: 4px 8px;
                    border-radius: 4px;
                    font-size: 11px;
                    font-weight: 600;
                }
                
                .vision-hotkey span {
                    font-size: 10px;
                    color: #718096;
                }
                
                @keyframes fadeInScale {
                    from {
                        opacity: 0;
                        transform: translate(-50%, -50%) scale(0.9);
                    }
                    to {
                        opacity: 1;
                        transform: translate(-50%, -50%) scale(1);
                    }
                }
                
                .capture-notification {
                    position: fixed;
                    top: 20px;
                    right: 20px;
                    background: rgba(0, 0, 0, 0.9);
                    color: white;
                    padding: 12px 20px;
                    border-radius: 6px;
                    border-left: 4px solid #48bb78;
                    z-index: 10000;
                    animation: slideInRight 0.3s ease-out;
                    /* Matches the preset and transparency toasts, which are both
                       already click-through. Without this the toast swallows
                       clicks in the top-right corner for its full 3s lifetime. */
                    pointer-events: none;
                }

                /* showNotification() is called with 'error' for Permission Denied,
                   Capture Timeout, Capture Failed, Queue Full, No Vision Model,
                   Analysis Failed and Processing Error, and 'warning' for Queue
                   Cleared, but every one of them inherited the success green. */
                .capture-notification.error {
                    border-left-color: #f56565;
                }

                .capture-notification.warning {
                    border-left-color: #ecc94b;
                }

                .capture-notification.info {
                    border-left-color: #6366f1;
                }
                
                @keyframes slideInRight {
                    from {
                        transform: translateX(100%);
                        opacity: 0;
                    }
                    to {
                        transform: translateX(0);
                        opacity: 1;
                    }
                }
            `;
            document.head.appendChild(style);
        }
    }
    
    // Configuration methods
    /**
     * @param {number} [maxImages] Images this vision model accepts in one
     *   request. Providers differ: Cerebras gemma-4-31b rejects a third image
     *   with HTTP 413, while Gemini handles four. The queue still holds 4;
     *   packForVision merges them down to this many images at Alt+P.
     */
    setVisionConfig(visionProvider, visionModel, maxImages) {
        this.visionConfig = {
            provider: visionProvider,
            model: visionModel
        };

        this.imagesPerRequest = Number(maxImages) > 0 ? Math.floor(Number(maxImages)) : DEFAULT_MAX_SCREENSHOTS;
        console.log('🔧 Vision config set:', this.visionConfig, `(${this.imagesPerRequest} images per request)`);
    }
    
    setProgrammingLanguages(languages) {
        this.programmingLanguages = languages;
        console.log('💻 Programming languages set:', this.programmingLanguages);
    }
    
    // Screenshot capture methods
    async captureScreenshot() {
        if (this.isCapturing) {
            this.showNotification('Capture in progress', 'Wait for the queue count to update before the next capture', 'warning');
            return false;
        }
        
        if (this.screenshotQueue.length >= this.maxScreenshots) {
            this.showNotification('❌ Queue Full', 'Remove some screenshots before taking more', 'error');
            return false;
        }
        
        this.isCapturing = true;
        
        try {
            if (appConfig.NATIVE_SCREENSHOT) {
                // macOS: the web view can only capture Aura's own window.
                const image = await this.captureNativeImage();
                const canvas = this.drawScaled(image, image.width, image.height);
                image.close();
                return await this.queueCanvas(canvas);
            }

            const frame = await this.captureSession.frame();
            try {
                const canvas = this.drawScaled(frame.source, frame.width, frame.height);
                return await this.queueCanvas(canvas);
            } finally {
                frame.dispose();
            }

        } catch (error) {
            console.error('❌ Screenshot capture failed:', error);

            if (error.name === 'NotAllowedError') {
                this.showNotification('Screen capture permission required', error.permissionHelp || 'Screen capture permission was denied', 'error', { permissionDenied: true });
            } else if (error.message.includes('timeout')) {
                this.showNotification('❌ Capture Timeout', 'Screenshot capture took too long', 'error');
            } else {
                this.showNotification('❌ Capture Failed', error.message, 'error');
            }
            return false;
        } finally {
            this.isCapturing = false;
        }
    }

    releaseCapture() {
        this.captureSession.release();
    }

    async captureNativeImage() {
        const response = await fetch('/api/screenshot', { method: 'POST' });
        if (!response.ok) {
            const { detail } = await response.json().catch(() => ({}));
            const error = new Error(detail || `Screenshot failed (${response.status})`);
            if (response.status === 403) {
                error.name = 'NotAllowedError';
                error.permissionHelp = detail;
            }
            throw error;
        }
        return createImageBitmap(await response.blob());
    }

    drawScaled(source, width, height) {
        const scale = Math.min(1, MAX_CAPTURE_EDGE_PX / Math.max(width, height));
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(width * scale);
        canvas.height = Math.round(height * scale);

        const ctx = canvas.getContext('2d');
        if (scale < 1) {
            ctx.imageSmoothingEnabled = true;
            ctx.imageSmoothingQuality = 'high';
            console.log(`📐 Capture scaled ${width}x${height} -> ${canvas.width}x${canvas.height}`);
        }
        ctx.drawImage(source, 0, 0, canvas.width, canvas.height);
        return canvas;
    }

    async queueCanvas(canvas) {
        // Convert to blob
        const blob = await new Promise(resolve => {
            canvas.toBlob(resolve, 'image/jpeg', 0.8);
        });

        if (!blob) throw new Error('Cannot encode the screenshot');

        // Add to queue
        const screenshot = {
            id: Date.now(),
            blob: blob,
            dataUrl: canvas.toDataURL('image/jpeg', 0.8),
            timestamp: new Date(),
            size: blob.size
        };

        this.addToQueue(screenshot);
        this.showNotification('📸 Screenshot Captured (Global)', `Added to queue (${this.screenshotQueue.length}/${this.maxScreenshots}) - ${formatShortcut('Alt+P')} to process`, 'success');

        return true;
    }
    
    // Queue management methods
    addToQueue(screenshot) {
        this.screenshotQueue.push(screenshot);
        this.updateQueueUI();
        console.log('📸 Screenshot added to queue:', screenshot.id);
    }
    
    removeFromQueue(screenshotId) {
        this.screenshotQueue = this.screenshotQueue.filter(s => s.id !== screenshotId);
        this.updateQueueUI();
        console.log('🗑️ Screenshot removed from queue:', screenshotId);
    }
    
    clearQueue() {
        this.screenshotQueue = [];
        this.updateQueueUI();
        this.showNotification('🗑️ Queue Cleared', 'All screenshots removed', 'warning');
        console.log('🗑️ Screenshot queue cleared');
    }
    
    updateQueueUI() {
        if (document.body?.classList.contains('keyboard-overlay')) return;
        document.getElementById('screenshot-queue')?.classList.toggle('hidden', this.screenshotQueue.length === 0);
        const queueGrid = document.getElementById('queue-grid');
        const processBtn = document.getElementById('process-queue-btn');
        const queueTitle = document.querySelector('.queue-title');
        
        if (!queueGrid || !processBtn) return;
        
        // Update title to show current vision model
        if (queueTitle && this.visionConfig) {
            const currentProvider = window.appState?.visionMode?.currentVisionProvider || 'primary';
            const providerType = currentProvider === 'primary' ? '1°' : '2°';
            queueTitle.textContent = `📸 Vision Queue (${providerType} ${this.visionConfig.model})`;
        }
        
        // Update process button
        processBtn.textContent = `Process (${this.screenshotQueue.length})`;
        processBtn.disabled = this.screenshotQueue.length === 0 || !this.visionConfig;
        
        // Update grid
        queueGrid.innerHTML = '';
        
        this.screenshotQueue.forEach(screenshot => {
            const item = document.createElement('div');
            item.className = 'screenshot-item';
            item.innerHTML = `
                <img src="${screenshot.dataUrl}" alt="Screenshot" class="screenshot-image">
                <button class="screenshot-remove" type="button" title="Remove screenshot">×</button>
                <div class="screenshot-info">
                    ${new Date(screenshot.timestamp).toLocaleTimeString()}
                    <br>${this.formatFileSize(screenshot.size)}
                </div>
            `;
            // Bind in JS rather than via an onclick attribute: keeps the numeric
            // id (removeFromQueue compares with !==, so a string would silently
            // never match) and drops the hidden dependency on a global.
            const removeBtn = item.querySelector('.screenshot-remove');
            if (removeBtn) {
                removeBtn.addEventListener('click', () => this.removeFromQueue(screenshot.id));
            }
            queueGrid.appendChild(item);
        });
    }
    
    formatFileSize(bytes) {
        if (bytes < 1024) return bytes + 'B';
        if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + 'KB';
        return Math.round(bytes / (1024 * 1024)) + 'MB';
    }
    
    // Vision processing methods
    async processQueue() {
        if (this.isProcessing) {
            this.showNotification('Analysis in progress', 'Wait for the current batch to finish', 'warning');
            return false;
        }
        if (this.screenshotQueue.length === 0 || !this.visionConfig) {
            this.showNotification('Nothing to analyze', 'Capture screenshots first', 'warning');
            return false;
        }
        this.isProcessing = true;
        const batch = [...this.screenshotQueue];
        const submitted = new Set(batch.map(item => item.id));
        try {
            const screenshots = await this.packForVision(batch.map(item => item.dataUrl));
            const result = await this.sendToVisionAI(screenshots);
            if (!result.success) {
                this.showNotification('Analysis failed', result.error || 'Try this batch again', 'error');
                return false;
            }
            // New captures made while analysis is running belong to the next batch.
            this.screenshotQueue = this.screenshotQueue.filter(item => !submitted.has(item.id));
            this.updateQueueUI();
            this.showNotification('Analysis complete', `${batch.length} screenshots analyzed together`, 'success');
            return true;
        } catch (error) {
            this.showNotification('Analysis failed', error.message, 'error');
            return false;
        } finally {
            this.isProcessing = false;
        }
    }

    /**
     * Fit the queue into the model's per-request image limit by merging
     * screenshots into labelled grids, so a 2-image model still sees all 4.
     * Returns the data URLs unchanged when the model accepts them all.
     */
    async packForVision(dataUrls) {
        if (dataUrls.length <= this.imagesPerRequest) {
            return dataUrls;
        }
        const images = await Promise.all(dataUrls.map(url => this.loadImage(url)));
        const packed = [];
        let start = 0;
        for (const size of groupSizes(images.length, this.imagesPerRequest)) {
            const group = images.slice(start, start + size);
            packed.push(size === 1 ? dataUrls[start] : this.mergeScreenshots(group, start, images.length));
            start += size;
        }
        console.log(`🧩 Merged ${dataUrls.length} screenshots into ${packed.length} images for ${this.visionConfig.model}`);
        return packed;
    }

    loadImage(dataUrl) {
        return new Promise((resolve, reject) => {
            const image = new Image();
            image.onload = () => resolve(image);
            image.onerror = () => reject(new Error('Could not read a queued screenshot'));
            image.src = dataUrl;
        });
    }

    mergeScreenshots(images, firstIndex, total) {
        const layout = gridLayout(images.map(img => ({ width: img.naturalWidth, height: img.naturalHeight })), MAX_CAPTURE_EDGE_PX);
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(layout.width * layout.scale);
        canvas.height = Math.round(layout.height * layout.scale);

        const ctx = canvas.getContext('2d');
        ctx.scale(layout.scale, layout.scale);
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = 'high';
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, layout.width, layout.height);
        ctx.font = `bold ${Math.round(LABEL_HEIGHT_PX * 0.6)}px sans-serif`;
        ctx.textBaseline = 'middle';

        images.forEach((image, i) => {
            const x = (i % layout.cols) * (layout.cellWidth + TILE_GAP_PX);
            const y = Math.floor(i / layout.cols) * (layout.cellHeight + TILE_GAP_PX);
            ctx.fillStyle = '#111111';
            ctx.fillRect(x, y, layout.cellWidth, LABEL_HEIGHT_PX);
            ctx.fillStyle = '#ffffff';
            ctx.fillText(`Screenshot ${firstIndex + i + 1} of ${total}`, x + 12, y + LABEL_HEIGHT_PX / 2);
            ctx.drawImage(image, x, y + LABEL_HEIGHT_PX);
        });

        return canvas.toDataURL('image/jpeg', 0.85);
    }

    async sendToVisionAI(screenshots) {
        if (!window.sendSocketMessage) return { success: false, error: 'Codex is not connected' };
        const requestId = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`;
        const payload = { screenshots, visionConfig: this.visionConfig,
            languages: this.programmingLanguages, request_id: requestId };
        return new Promise(resolve => {
            const finish = result => {
                clearTimeout(timeout);
                if (window.visionAnalysisRequestId === requestId) {
                    window.visionAnalysisResolver = null;
                    window.visionAnalysisRequestId = null;
                }
                resolve(result);
            };
            const timeout = setTimeout(() => finish({ success: false, error: 'Codex analysis timed out. Your screenshots are still queued.' }), visionTimeoutMs(this.visionConfig.provider));
            window.visionAnalysisRequestId = requestId;
            window.visionAnalysisResolver = finish;
            try {
                // Install the resolver before publishing, including fast local replies.
                window.sendSocketMessage('vision_analysis', payload);
            } catch (error) {
                finish({ success: false, error: error.message });
            }
        });
    }

    // UI methods
    showVisionMode(isActive) {
        if (isActive) {
            this.insertQueueUI();
            const queueElement = document.getElementById('screenshot-queue');
            if (queueElement) {
                queueElement.classList.remove('hidden');
            }
            
            this.showVisionModeIndicator();
        } else {
            const queueElement = document.getElementById('screenshot-queue');
            if (queueElement) {
                queueElement.classList.add('hidden');
            }
            
            this.hideVisionModeIndicator();
        }
    }
    
    showVisionModeIndicator() {
        if (document.body?.classList.contains('keyboard-overlay')) return;
        // Remove existing indicator
        this.hideVisionModeIndicator();
        
        const indicator = document.createElement('div');
        indicator.id = 'vision-mode-indicator';
        indicator.className = 'vision-mode-indicator';
        indicator.innerHTML = `
            <div class="vision-mode-content">
                <h3>👁️ Vision Mode Active (Global)</h3>
                <p>Ready to capture and analyze screenshots anywhere!</p>
                <div class="vision-hotkeys">
                    <div class="vision-hotkey">
                        <kbd>${formatShortcut('Alt+S')}</kbd>
                        <span>Capture</span>
                    </div>
                    <div class="vision-hotkey">
                        <kbd>${formatShortcut('Alt+P')}</kbd>
                        <span>Process</span>
                    </div>
                    <div class="vision-hotkey">
                        <kbd>${formatShortcut('Alt+T')}</kbd>
                        <span>Switch Model</span>
                    </div>
                    <div class="vision-hotkey">
                        <kbd>${formatShortcut('Alt+V')}</kbd>
                        <span>Exit Vision</span>
                    </div>
                </div>
                <p style="font-size: 11px; opacity: 0.8; margin-top: 10px;">
                    🌍 Works globally - no need to focus this app!
                </p>
            </div>
        `;
        
        document.body.appendChild(indicator);
        
        // Auto-hide after 4 seconds (bit longer for global message)
        setTimeout(() => {
            this.hideVisionModeIndicator();
        }, 4000);
    }
    
    hideVisionModeIndicator() {
        const indicator = document.getElementById('vision-mode-indicator');
        if (indicator) {
            indicator.remove();
        }
    }
    
    showNotification(title, message, type = 'info', details = {}) {
        if (document.body?.classList.contains('keyboard-overlay')) {
            // Successful captures and queue changes are silent in the overlay.
            // Errors use the existing footer, never a floating toast or panel.
            if (type === 'error') {
                window.dispatchEvent(new CustomEvent('aura-notice', {
                    detail: { ...details, message: `${title}: ${message}`, error: true }
                }));
            }
            return;
        }
        // Remove existing notification
        const existing = document.getElementById('capture-notification');
        if (existing) existing.remove();
        
        const notification = document.createElement('div');
        notification.id = 'capture-notification';
        notification.className = `capture-notification ${type}`;
        notification.innerHTML = `
            <div style="font-weight: 600; margin-bottom: 4px;">${title}</div>
            <div style="font-size: 12px; opacity: 0.8;">${message}</div>
        `;
        
        document.body.appendChild(notification);
        
        // Auto-hide after 3 seconds
        setTimeout(() => {
            if (notification.parentNode) {
                notification.remove();
            }
        }, 3000);
    }
    
    // Public API methods
    getQueueStatus() {
        return {
            count: this.screenshotQueue.length,
            maxCount: this.maxScreenshots,
            totalSize: this.screenshotQueue.reduce((sum, s) => sum + s.size, 0),
            isConfigured: !!this.visionConfig
        };
    }
    
    isReady() {
        return !!this.visionConfig && this.programmingLanguages.length > 0;
    }
}

// Create global instance
const screenshotService = new ScreenshotService();

// Make it globally accessible
window.screenshotService = screenshotService;

export default screenshotService;
