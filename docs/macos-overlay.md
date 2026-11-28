# Aura's Mac keyboard overlay

Aura starts directly as a borderless, non-key, click-through surface. There are
no setup/profile/provider/preflight views. `overlay_config.json` provides the
Codex model, assistant instructions, and language preferences before startup.
The app automatically connects local Codex for text and screenshots, with voice
off. Its floating level and collection behaviors let it join other Spaces,
Stage Manager groups, and eligible full-screen applications.

The native flags are applied synchronously in pywebview's `before_show` event,
before any frame is displayed. A small Cocoa backend subclass omits pywebview's
normal `NSApplication` activation on first show. A missing permission, local
configuration error, or Codex error never changes the window into a clickable
setup page.

Option+R summons and captures the pointer's display; Option+S queues a capture;
Option+P analyzes it; Option+Shift+R clears the queue. Option+O reloads local
configuration and reconnects. Option+Z or Option+Esc hides/shows the overlay;
Option+Shift+Q quits. Configuration is never edited inside the overlay.

The capture path resolves the pointer display through NSScreen on the main UI
thread, then matches its display ID to ScreenCaptureKit. On macOS 14+, capture
uses SCScreenshotManager inside Aura, not a new command-line process per shot.
Its filter excludes Aura's own windows; audio and cursor capture are disabled.
The image is encoded directly into JPEG bytes, with no temporary screenshot file.
Capture requests remain serialized and opacity is restored on error. Older Macs
without this API retain the legacy screencapture fallback. macOS consent and any
OS renewal prompts still apply; Aura does not cache a fake permission grant.

Aura registers its 21 exact chords with macOS RegisterEventHotKey on the main
thread. This delivers only those shortcuts, without monitoring ordinary typing
or requiring general input-monitoring permission. The exclusive registration
flag respects existing hotkey owners. Conflicts are exposed through /api/overlay
and the read-only footer. Registration is considered ready only if Quit was
registered successfully. Press/release events feed the same command dispatcher;
held keys cannot toggle or capture repeatedly. If registration fails, a previously
authorized event tap is the fallback. If neither path works, stop the Python
process in Activity Monitor using the PID shown in the footer. Screen Recording
approval is still controlled by macOS; no permission database is modified.

Apple documents `NSWindow.SharingType.none` as a legacy value that should not be
used to omit content from capture. Aura does not promise invisibility to every
meeting app, recorder, or detection system. See Apple's
[sharing-type documentation](https://developer.apple.com/documentation/appkit/nswindow/sharingtype-swift.enum/none).
Share a specific app window, or hide Aura before sharing, when privacy matters.

## Reference review

- [Evadus Lite](https://github.com/Evadus-wtf/evadus-lite), reviewed locally at
  the commit recorded below: `MainWindow.xaml` uses a borderless transparent WPF
  window. `CaptureActiveScreen` in `MainWindow.xaml.cs` selects the display under
  the cursor instead of assuming the primary screen. That Windows code is not
  used as an Aura runtime dependency. No GPL source was copied into Aura's MIT
  codebase; the Mac behavior is implemented with Cocoa and macOS capture APIs.
- [REA](https://github.com/morluto/rea) is an analysis toolkit, not an overlay
  runtime. REA 6.8.0's documented static JavaScript analysis and evidence-summary
  commands were run against Aura's web directory from an isolated temporary
  tooling directory. The baseline evidence examined 24 relevant files, parsed
  23 JavaScript files, and reported zero parse failures. This is static evidence,
  not a validation of OS focus or full-screen behavior. REA's agent configuration
  and the app's dependencies were not changed.
- Apple's [canJoinAllSpaces](https://developer.apple.com/documentation/appkit/nswindow/collectionbehavior-swift.struct/canjoinallspaces),
  [fullScreenAuxiliary](https://developer.apple.com/documentation/appkit/nswindow/collectionbehavior-swift.struct/fullscreenauxiliary),
  and [canJoinAllApplications](https://developer.apple.com/documentation/appkit/nswindow/collectionbehavior-swift.struct/canjoinallapplications)
  describe the collection behaviors used for Spaces, full-screen apps, and Stage
  Manager. System permission, protected content and OS window-management policies
  still apply.

## Validation

Mocked tests cover two-display selection, negative display coordinates, compact
displays, borderless/click-through flags, show-without-activation, non-activating startup, permission status, repeated hotkey presses, native capture cleanup,
and browser stream reuse. Actual OS permission approval and verification over a
full-screen app must be done on the Mac running Aura; these tests do not capture
the user's desktop or change privacy settings.

Reference revisions:

- Evadus Lite: `f3a7a4a7f5e111397426aca902b643eb1e5c2566`
- REA: `d48e472fa6a664cacbb400560e673533005795ce`

Aura uses macOS accessory activation policy: no Dock icon or Command-Tab entry.
The process remains visible in Activity Monitor. The overlay follows the Mac's light/dark appearance through a live CSS media
query. Both palettes use faint neutral gray text with a fully clear background, no
border, no shadow, and no blur. Answer cards and code have transparent backgrounds; syntax highlighting
is disabled, including if a Prism global is supplied elsewhere. Window opacity
shortcuts apply on top of these styles.

## Screenshot batches and conversation continuity

Option+S captures one image; Option+R shows Aura on the current display and
captures one image. Neither sends data to the model. The queue holds up to four.
Option+P sends the entire current queue as one request; Codex accepts the four
separate images, so they are not merged or sent as four turns. After success,
only the submitted images are removed. Failure retains the batch, duplicate
Analyze presses are blocked, and captures added in flight remain queued.

Aura's text and vision clients share one saved Codex thread. The next batch uses
`thread/resume` with `excludeTurns=true`, not a new thread. The model retains
its conversation while Aura receives only thread metadata, avoiding a large
response containing all historical screenshot bytes. The thread pointer persists across restarts in
`~/Library/Application Support/Aura/codex-chat.json`; no credential is stored
there. Option+N resets that pointer and clears the overlay display/queue, keeping
the previous native Codex chat saved. Option+O reconnects/configures without
resetting the thread. The installed Codex app-server JSON schemas were used to
verify the thread start/resume/name contracts.

All twenty-one enabled Mac chords are covered by callback tests through both the
registered-shortcut adapter and the command dispatcher, including Quit. Rapid
commands use an in-process FIFO instead of an overwritten temp file. Opacity
presets are checked through the UI request methods and backend native-alpha
call (10% / 70% / 100%), with bracket adjustments clamped at 5–100%. Mock callbacks do not replace
a physical keyboard check. Live runtime verification accepted all 20 registered
chords with no conflicts; Screen Recording preflight returned true on this Mac.


Capture feedback is silent in keyboard-overlay mode: no screenshot toast,
thumbnail queue, or vision-mode popup is inserted. Capture errors go to the
existing read-only footer through the aura-notice event. The header status dot
is absent. macOS privacy permissions and indicators are managed by the OS.


After a successful screenshot, Aura treats the capture as authoritative evidence
that screen access works. It replaces cached startup permission state and clears
a previous denial from the footer, while preserving any analysis already in
progress. A real denial is never suppressed. Screen Recording permission belongs
to the launching app in macOS; changing between Terminal, an editor, and another
launcher may require granting that app access in System Settings. Consent and
visibility in other recording software remain under macOS/application control.


## Start Aura without Terminal

Control+Option+Command+A is registered by the per-user local.aura.keyboard launch
agent, separately from the overlay's 20 shortcuts. Closing Aura leaves this
launcher active; RunAtLoad/KeepAlive make it available after login. It has no
window or Dock icon, and does not monitor ordinary typing. Launch-key repeats
are suppressed.

The helper calls the same launcher as the aura Terminal command. A shared PID
record and lock avoid duplicate app instances; the existing app is shown through
its loopback API only after the returned process ID matches. Showing the overlay
does not take a screenshot or start a new Codex chat.

A runtime copy and its venv live in Application Support, because launchd cannot
read this project from protected Documents without separate consent. Only app
code, overlay configuration, and dependencies are installed; source .env and
remote provider secrets are excluded. The Codex chat pointer stays in its
original state directory. The original codebase stays editable.


The launch/show path uses /api/overlay/reveal: unhide the app without activation,
restore a minimized window, reposition to the pointer display, apply status-window
level and 10% opacity, and keep mouse pass-through. The launcher reports success
only after native visibility and opacity are checked. Capture-only summon keeps
the user-selected opacity. /api/overlay includes native visibility, active-Space
state, opacity, level, and the overlay frame for diagnosis.


Fresh Mac launches apply the shared 10% default before the first visible frame.
The startup keyboard shortcut and Terminal command both restore 10% when showing
an already-running app. Higher-opacity presets remain available for reading.
Screen Recording is checked each time before capture. When it is already enabled,
Aura does not request it again; denied access gets at most one app-requested prompt
per run. The OS may independently require consent and cannot be pre-approved by
Aura. Keyboard registration does not require broad input-monitoring permission;
voice/microphone access stays disabled in the screenshot-only overlay.
