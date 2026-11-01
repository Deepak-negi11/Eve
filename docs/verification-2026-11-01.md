# Verification: 1 November 2026

- Python suite: 109 passed. JavaScript suite: 118 passed. Syntax/diff checks passed.
- Startup and launch/reveal share a 10% opacity default; native startup applies it
  before first show. Existing-instance success checks validate the actual value.
- Installed ScreenCaptureKit/CoreMedia bindings matching the existing PyObjC 13.0.
  The documented screenshot/content APIs and JPEG encoder are present on this Mac.
- On macOS 14+, screenshot requests stay in Aura's process through
  SCScreenshotManager. Tests cover display-ID mapping, own-window exclusion,
  audio/cursor disabled, JPEG encoding, denial, disconnection, timeouts, and late
  callbacks. A real denial never silently falls back to a second capture process.
- Older macOS retains the legacy tool fallback. OS consent checks remain in place.
- Live runtime reports capture_backend=ScreenCaptureKit, screen_recording_ready=true,
  native opacity=0.1, visible=true, on_active_space=true, and all global keys ready.
  The background helper also reported screen_recording_ready=true after restart.
- Capture tests mock native frames; the agent did not capture the user's desktop.
  Repeated-popup behavior requires manual verification because macOS owns consent.

- Manual check after installation: the user pressed Option+S twice and confirmed
  that macOS showed no permission popup. This validates the observed two-capture
  flow; it does not promise exemption from future OS consent or renewal prompts.
