# Verification: 31 October 2026

- Python suite: **88 passed** (`venv/bin/python -m unittest discover -s tests -p 'test_*.py'`).
- JavaScript suite: **114 passed** (`npm test`).
- All **20 enabled Mac shortcut chords** exercised through their real callbacks
  with native input mocked. Repeated key-down does not duplicate actions; FIFO
  delivery preserves four capture commands followed by Analyze.
- Four sequential captures fill the queue; a fifth is refused. Analyze sends all
  four images in one request. Duplicate Analyze is blocked, failed batches stay
  queued, and new captures made during analysis survive for the next batch.
- Real local Codex test: four generated red/green/blue/yellow images sent in one
  turn; a later turn without images recalled their colors and a random test code
  in the same saved thread.
- Real Aura WebSocket pipeline: startup succeeded; one four-image batch produced
  one correlated response; a second batch reused the same Codex thread; New Chat
  cleared the saved thread pointer. The synthetic verification chats were
  archived afterward. No user desktop screenshot was captured or sent.
- Python/JavaScript syntax checks and `git diff --check` passed.

- Added registered macOS hotkeys as the primary input backend, with an already
  authorized event tap as fallback. The registered route needs no broad keyboard
  monitoring permission. No native input was synthesized.
- Actual native app runtime: `/api/overlay` reported `enabled=true`,
  `keyboard_ready=true`, `keyboard_backend=registered-hotkeys`, no unavailable
  shortcuts, and `screen_recording_ready=true`. All 20 registrations were accepted
  by macOS, including Quit. Aura is running from `venv/bin/python`.
- New tests exercise all 20 registered callback paths without Accessibility,
  the Quit-to-window-destroy path, exact native opacity values 0.1/0.7/1.0,
  and bracket clamps at 0.05/1.0. Carbon C API tests cover repeat suppression,
  registration conflicts, cleanup, and refusing readiness if Quit is unavailable.

Physical key presses over other applications and real desktop capture were not
performed by the test runner. Their code paths use native mocks; the Codex tests
use generated images. The OS registration/preflight checks are live, read-only
evidence and do not substitute for a manual physical-keyboard check.


## System appearance and faint code styling

- JavaScript suite: 114 passed after the appearance change.
- Browser checks rendered the same generated answer and code in light/dark
  embedded appearance contexts. Computed panel backgrounds were respectively
  rgba(250,250,250,.12) and rgba(20,20,20,.12), with no blur.
- Legacy vision styles were injected after the overlay stylesheet. Bold text
  remained neutral; cards had transparent backgrounds and no left border. Code
  and an intentionally colored keyword resolved to the same gray in each theme.
- Prism assets are no longer loaded by the overlay; streaming renderers also
  bypass highlighting in keyboard-overlay mode.


## Clear background and silent capture feedback

- 115 JavaScript tests passed; 22 targeted Python overlay/startup tests passed.
- Browser comparison using identical underlying pages: html, body, and the panel
  all computed to rgba(0,0,0,0), with no border, shadow, blur, dot, or capture toast.
  Sampled blank page/card pixels matched exactly between the two panels.
- Native window tests verify setOpaque(False), clear background, no shadow, and
  permanent mouse pass-through. Successful capture/queue feedback creates no
  popup DOM; errors emit an event for the existing footer. Four-image batching
  remains covered by the screenshot tests. The earlier 12% tint is now removed.


## Saved screenshot chat exceeded the local stdio reader limit

- Runtime error: Separator is not found, and chunk exceed the limit. This
  originates from the local asyncio line reader, independently of account quota.
- thread/resume now sets excludeTurns=true using the installed Codex app-server
  schema. It retains the model conversation without returning historical images
  in one response. The saved Aura chat resumed with zero returned turns and a
  3,046-byte metadata response; no user chat or saved state was reset.
- The bounded stdio event allowance is 32 MiB, covering current multi-image
  notifications. A subprocess regression handles a 9 MiB event successfully.
- Failed vision results are explicitly unsuccessful and carry the actual error,
  so they are no longer displayed as successful analysis or cleared from queue.
- 91 Python tests and 115 JavaScript tests passed. Live isolated Codex test:
  four generated colored images produced an answer; a follow-up without images
  recalled the random token and colors in the same thread. Only that temporary
  verification chat was archived. No desktop capture was used for this check.


## Permission recovery and cached footer warnings

- The running Aura process reported screen_recording_ready=true during diagnosis.
- Successful capture now clears its previous permission error and cached startup
  warning. A denied capture retains actionable help; an in-flight analysis label
  survives capturing another image. No success toast is added.
- 118 JavaScript tests and 6 native-capture Python tests passed. The controller
  regression tests execute the actual entrypoint with mocked native capture. No
  real desktop image was captured and no privacy permission was changed.


## Start Aura by keyboard, independently of its window

- Control+Option+Command+A registered successfully in a separate per-user
  LaunchAgent. The helper stays available after Aura quits and starts at login.
- macOS denied background reads of the project under Documents. Installed only
  app code/configuration/dependencies into Application Support; source .env/API
  secrets were excluded. No Full Disk Access was requested.
- The user confirmed the shortcut opens Aura from a closed state. The launcher
  log records a new app PID, and the Terminal launcher recognizes that same
  instance. Existing-app summon is checked to avoid taking a screenshot or
  starting another instance.
- 100 Python tests passed, including launch-key registration conflicts, repeat
  suppression, server/PID validation, and runtime copy contents. Agent plist and
  Python syntax checks passed. No OS keypresses were synthesized.
- The keyboard-launched app reported keyboard_ready=true and healthy Codex
  clients. Screen Recording preflight was false for this background launch;
  the macOS approval for its launching context still needs confirmation.


## Launch shortcut received but overlay not apparent

- The helper log showed repeated launch-key delivery and successful summon calls.
  Replaced this weak success signal with explicit reveal and native diagnostics.
- Native startup check: visible=true, on_active_space=true, level=25. Existing-app
  reveal restores 70% opacity and preserves mouse pass-through/non-key focus.
- 103 Python tests passed, including hidden-window recovery and refusing to call a
  hidden window successfully revealed. Python syntax and diff checks passed.
- The user pressed Control+Option+Command+A after the fix and confirmed that the
  overlay appears. No OS keypresses were synthesized by the agent.
