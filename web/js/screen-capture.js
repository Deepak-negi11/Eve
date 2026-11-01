// Own one display stream for the session. Never stop borrowed audio tracks.
export class ScreenCaptureSession {
    constructor() {
        this.stream = null;
        this.pendingStream = null;
        this.generation = 0;
    }

    async getTrack() {
        const borrowed = globalThis.window?.getScreenVideoTrack?.();
        if (borrowed?.readyState === 'live') return borrowed;
        const track = this.stream?.getVideoTracks()[0];
        if (track?.readyState === 'live') return track;
        if (this.pendingStream) return this.pendingStream;
        const media = globalThis.navigator?.mediaDevices;
        if (!media?.getDisplayMedia) throw new Error('Screen capture is unavailable. Use the Aura desktop app.');

        const generation = this.generation;
        this.pendingStream = (async () => {
            const stream = await media.getDisplayMedia({ video: { displaySurface: 'monitor' }, audio: false });
            const videoTrack = stream.getVideoTracks()[0];
            if (generation !== this.generation || !videoTrack || videoTrack.readyState !== 'live') {
                stream.getTracks().forEach(item => item.stop());
                throw new Error('Screen capture session ended. Start a session and try again.');
            }
            this.stream = stream;
            videoTrack.addEventListener('ended', () => {
                if (this.stream === stream) this.stream = null;
            }, { once: true });
            return videoTrack;
        })();
        try {
            return await this.pendingStream;
        } finally {
            this.pendingStream = null;
        }
    }

    release() {
        this.generation++;
        this.stream?.getTracks().forEach(track => track.stop());
        this.stream = null;
    }

    async frame() {
        const track = await this.getTrack();
        const video = document.createElement('video');
        video.muted = true;
        video.playsInline = true;
        const dispose = () => { video.pause(); video.srcObject = null; };
        try {
            await new Promise((resolve, reject) => {
                const finish = error => {
                    clearTimeout(timer);
                    video.onloadeddata = video.onerror = null;
                    error ? reject(error) : resolve();
                };
                const timer = setTimeout(() => finish(new Error('Video load timeout')), 5000);
                video.onloadeddata = () => finish();
                video.onerror = () => finish(new Error('Cannot read the shared screen'));
                video.srcObject = new MediaStream([track]);
                Promise.resolve(video.play()).then(() => {
                    if (video.readyState >= 2 && video.videoWidth > 0) finish();
                }, finish);
            });
            return { source: video, width: video.videoWidth, height: video.videoHeight, dispose };
        } catch (error) {
            dispose();
            throw error;
        }
    }

}
