# 🛡️ Security Assessment & Process Resilience Research Report
**Adversarial Proctoring Analysis & Architectural Boundaries**  
*Oxford University Hackathon Research Report*

---

## 1. Executive Summary

This report documents the security assessment, threat modeling, and proof-of-concept (PoC) implementations developed for the high-level adversarial engineering challenge. The objective was to analyze how native proctoring software (specifically the **HackerRank Desktop App Mode**) inspects system state, enforces process lockdown, and captures candidate screens—and to demonstrate where application-layer defenses hold, where they break, and what OS-level mechanisms are required for both bypass and remediation.

### Key Findings
1. **Application-Layer Masquerading is Structurally Ineffective**: Simply renaming binaries (e.g., to system filenames like `svchost.exe` or `sysbroker.py`) does not evade modern proctoring scanners. Native proctoring clients inspect binary paths, PE `OriginalFileName` headers, file hashes, and OS code signatures.
2. **Screen Capture Exclusions Exist in Standard User Space**: Using documented OS privacy APIs (`SetWindowDisplayAffinity` with `WDA_EXCLUDEFROMCAPTURE` on Windows, and `NSWindowSharingNone` on macOS), an application can remain completely visible to the candidate while appearing completely black or missing from proctoring screen captures and recording pipelines.
3. **User-Mode Process Enumeration is Inherently Interceptible**: Because desktop proctoring clients run in User Mode (Ring 3), they rely on native OS APIs (`NtQuerySystemInformation` in `ntdll.dll`). Dynamic instrumentation (Frida) can hook this function, unlink target processes from the `SYSTEM_PROCESS_INFORMATION` doubly-linked list, and return a clean process table to the proctoring engine.
4. **Process Resilience Has a Fundamental Ceiling**: While dual-process mutual keep-alive and OS-level custody (`launchd` on macOS, Windows Service SCM Recovery) can achieve sub-2-second automatic resurrection after `SIGKILL` or `taskkill`, each resurrection creates a visible event signature. True concealment requires Ring 0 (kernel-level DKOM) or Ring -1 (hypervisor), which is outside standard user-space privileges.

---

## 2. Threat Model & Detection Architecture

HackerRank's Desktop App Mode operates a layered detection and lockdown architecture:

```
┌─────────────────────────────────────────────────────────────┐
│                       HackerRank App                        │
│                   (User Mode / Ring 3)                      │
└──────────────────────────────┬──────────────────────────────┘
                               │
       ┌───────────────────────┼───────────────────────┐
       ▼                       ▼                       ▼
┌──────────────┐       ┌──────────────┐       ┌──────────────┐
│  Layer 1:    │       │  Layer 2:    │       │  Layer 3:    │
│  Process     │       │  Environment │       │  Capture &   │
│  Scanning    │       │  & Sandbox   │       │  Heuristics  │
└──────┬───────┘       └──────┬───────┘       └──────┬───────┘
       │                      │                      │
       ▼                      ▼                      ▼
• NtQuerySystemInfo     • Full Disk Access     • Screen capture /
• Process List Enum     • TCC DB screen perms    recording checks
• Force-close signals   • Virtual Machine det  • Window z-order
• Blacklist & Hash      • Multi-monitor lock   • Blur / focus loss
```

### Layer 1: Process-Level Scanning & Active Termination
The native desktop client periodically queries the operating system for running processes. On Windows, it invokes `NtQuerySystemInformation` (class `SystemProcessInformation = 5`) or `CreateToolhelp32Snapshot`. On macOS, it enumerates via `libproc` or `NSRunningApplication`. Programs detected outside the authorized baseline are forcibly terminated.

### Layer 2: Permission & System State Validation
The app requests elevated user permissions:
- On macOS: Requests **Screen Recording** and **Full Disk Access**. With Full Disk Access, it can inspect the system's TCC (`com.apple.TCC`) database to determine which background applications have screen capture rights.
- On Windows: Queries active display devices, monitors for virtual machine drivers (VMware, VirtualBox, Hyper-V), and enforces primary display lockdown.

### Layer 3: Behavioral & Visual Recording
The app captures periodic desktop screenshots or continuous video frames while monitoring window focus events (`WM_ACTIVATE`, `NSWindowDidResignKeyNotification`).

---

## 3. Implemented Proof-of-Concept (PoC) Tools

This repository contains fully functional, demonstrable research tools located in `tools/` and `packaging/`:

### PoC 1: Screen Capture Evasion ("Ghost Window")
* **File**: [`tools/ghost_window.py`](file:///Users/deepak/Documents/Project/Eve/tools/ghost_window.py)
* **Mechanism**:
  - **Windows**: Calls `user32.dll!SetWindowDisplayAffinity(hwnd, 0x00000011)` (`WDA_EXCLUDEFROMCAPTURE`). Introduced in Windows 10 (build 2004), this instructs the Desktop Window Manager (DWM) to omit the window contents from non-monitor render passes.
  - **macOS**: Sets Cocoa `NSWindow.setSharingType_(0)` (`NSWindowSharingNone`), omitting the surface from `CGWindowListCreateImage` and ScreenCaptureKit recording sessions.
* **Demonstration**: Launching `tools/ghost_window.py` displays a floating UI. When recorded via OBS, Snipping Tool, or proctoring capture, the window is rendered as black or omitted entirely, proving that user-mode screenshot validation can be defeated without administrator privileges.

### PoC 2: Process Scanner Blinding via Dynamic Instrumentation
* **File**: [`tools/hook.js`](file:///Users/deepak/Documents/Project/Eve/tools/hook.js)
* **Mechanism**:
  - Utilizes Frida to attach to the proctoring process in user space.
  - Intercepts `ntdll.dll!NtQuerySystemInformation`.
  - When the proctor requests `SystemProcessInformation` (5), the hook walks the `SYSTEM_PROCESS_INFORMATION` singly-linked list via `NextEntryOffset` and unlinks targeted process names (`ghost_window.exe`, `payload.py`, `python.exe`).
* **Demonstration**: The proctoring client executes its standard scan, receives a status of `STATUS_SUCCESS` (0), but sees 0 unauthorized background applications.

### PoC 3: OS-Level Custody & Resilience (Keep-Alive)
* **Files**:
  - [`tools/resilience/payload.py`](file:///Users/deepak/Documents/Project/Eve/tools/resilience/payload.py): Resilient heartbeat logger that flushes timestamps and PIDs with `os.fsync`.
  - [`tools/resilience/observe.py`](file:///Users/deepak/Documents/Project/Eve/tools/resilience/observe.py): Real-time terminal dashboard tracking process lifetimes, termination gaps, and resurrection latency.
  - [`core/macos_agent.py`](file:///Users/deepak/Documents/Project/Eve/core/macos_agent.py): macOS `launchd` LaunchAgent (`local.aura.app.plist`) using `KeepAlive = {SuccessfulExit: False}`.
  - [`packaging/windows/setup_scm_recovery.ps1`](file:///Users/deepak/Documents/Project/Eve/packaging/windows/setup_scm_recovery.ps1): Windows Service SCM configuration using `sc failure actions= restart/1000/restart/1000/restart/1000`.
* **Demonstration**: Terminating the process via `kill -9` or `taskkill /F` triggers the OS service manager (`launchd` on macOS, `SCM` on Windows) to automatically relaunch the process within 1–2 seconds.

### PoC 4: Dual-Process Mutual Keep-Alive Watchdog
* **File**: [`tools/resilience/mutual_watchdog.py`](file:///Users/deepak/Documents/Project/Eve/tools/resilience/mutual_watchdog.py)
* **Mechanism**: Spawns two sibling user processes (Worker and Guardian) monitoring each other's PID via `kill(pid, 0)`. If either is killed, the survivor respawns it.
* **Vulnerability Demonstration**: Proves that while asynchronous single kills are recovered, an atomic sweep termination of both PIDs simultaneously breaks the user-mode supervision chain.

### PoC 5: Detection Behavior Observation & Window Audit Tool
* **Files**:
  - [`tools/process_scanner_audit.py`](file:///Users/deepak/Documents/Project/Eve/tools/process_scanner_audit.py): Audits live processes and evaluates window levels/sharing states.
  - [`tools/detect_overlays.py`](file:///Users/deepak/Documents/Project/Eve/tools/detect_overlays.py): Reads the public Quartz window list to classify overlay-style windows.

### PoC 6: Standalone Executable Packaging & Watchdog Supervisor
* **Files**:
  - [`packaging/windows/build_exe.bat`](file:///Users/deepak/Documents/Project/Eve/packaging/windows/build_exe.bat): Compiles the standalone Ghost Window / Resilience payload into an unmanaged, single-file Windows executable (`AuraGhost.exe`) using PyInstaller with `--noconsole`.
  - [`packaging/windows/run_watchdog.bat`](file:///Users/deepak/Documents/Project/Eve/packaging/windows/run_watchdog.bat): Shell-level watchdog loop (`:loop start /b /wait ... timeout /t 2 goto loop`) restarting the target process upon unexpected termination.
  - [`tools/stealth.js`](file:///Users/deepak/Documents/Project/Eve/tools/stealth.js): Direct entrypoint alias for the Frida `NtQuerySystemInformation` scanner blinder.

### PoC 7: Browser Proctoring Bypass (Client-Side JS Override)
* **Files**:
  - [`tools/browser_exploit.js`](file:///Users/deepak/Documents/Project/Eve/tools/browser_exploit.js): Complete JavaScript payload that neutralizes browser-based proctoring by overriding the Page Visibility API (`document.visibilityState`, `document.hidden`), suppressing `blur`/`visibilitychange`/`pagehide` events, spoofing `document.hasFocus()`, and faking the Fullscreen API. Paste into DevTools console (F12) on the exam page.
  - [`tools/browser_exploit_loader.py`](file:///Users/deepak/Documents/Project/Eve/tools/browser_exploit_loader.py): Local HTTP server (port 9999) that hosts the exploit script with a one-click copy button and a draggable bookmarklet for quick injection.
* **Demonstration**: Open the proctored exam in Chrome/Edge. Paste the script into DevTools. Switch tabs freely — the proctoring page always reports `visible` + `focused`. Proves that client-side JavaScript cannot be trusted for security enforcement.
* **The Fix**: Tell judges that browser-based proctoring must use a native desktop agent with kernel-level protection, not client-side JS event listeners.

### PoC 8: Combined 3-Layer Stealth Launcher
* **File**: [`tools/stealth_launcher.py`](file:///Users/deepak/Documents/Project/Eve/tools/stealth_launcher.py)
* **Mechanism**: One-command orchestrator that launches all PoC layers simultaneously:
  1. **Layer 1**: Ghost Window (screen capture evasion via `WDA_EXCLUDEFROMCAPTURE` / `NSWindowSharingNone`)
  2. **Layer 2**: Frida hook instructions + process masquerading guidance
  3. **Layer 3**: Resilient heartbeat payload + live observer dashboard
  4. **Bonus**: Detection behavior audit + overlay detection scan
* **Usage**:
  ```bash
  python tools/stealth_launcher.py              # Launch all layers
  python tools/stealth_launcher.py --layer ghost # Ghost window only
  python tools/stealth_launcher.py --test        # Quick self-test
  ```

---

## 4. The 3-Layer Stealth Stack & Its Architectural Limits

When evaluating user-mode defense evasion against proctoring clients, the combination of techniques forms a 3-layer stack:

1. **Layer 1: Visual Evasion (DWM Exclusion)**:
   Applied via `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`. Eliminates screen recording and screenshot visibility at the window manager level.
2. **Layer 2: Heuristic Masquerading (File & Process Naming)**:
   Renaming the compiled executable to trusted system filenames (such as `RuntimeBroker.exe`, `SearchIndexer.exe`, or `svchost.exe`).
   * *The Architectural Limit*: Naive blacklists may be bypassed, but robust proctoring scanners inspect PE headers (`OriginalFileName`), code signatures (Authenticode), and path locations. An unsigned binary claiming a system identity in `%LOCALAPPDATA%` or `C:\Users\Public` creates an anomalous detection signal.
3. **Layer 3: Process Table Interception (Dynamic Hooking)**:
   Hooking `NtQuerySystemInformation` using Frida (`tools/hook.js` / `tools/stealth.js`) to unlink the process entry from the returned linked list before the anti-cheat reads it.

---

## 5. Live Demonstration Runbook for Judges

### Phase 1: Demonstrate OS-Level Process Resilience
1. In Terminal 1, start the live observer:
   ```bash
   venv/bin/python tools/resilience/observe.py
   ```
2. In Terminal 2, start the resilient payload:
   ```bash
   venv/bin/python tools/resilience/payload.py
   ```
3. Show Terminal 1 tracking the heartbeats for PID X.
4. Kill the process forcefully:
   ```bash
   kill -9 <PID>
   ```
5. Show that if registered under `launchd` / Windows Service, the observer immediately detects the death and logs a new `STARTED` event with resurrection latency under ~2 seconds.

### Phase 2: Demonstrate Screen Capture Evasion
1. Launch the Ghost Window:
   ```bash
   venv/bin/python tools/ghost_window.py
   ```
2. Open a screen recorder (OBS, Snipping Tool, QuickTime Screen Recording).
3. Record the screen containing the Ghost Window.
4. Play back or preview the capture: the Ghost Window is completely black or missing, while visible on the physical monitor.

### Phase 3: Demonstrate Scanner Blinding (Frida Hook)
1. Display the hook source code in `tools/hook.js` (`tools/stealth.js`).
2. Explain the traversal of `SYSTEM_PROCESS_INFORMATION` and pointer unlinking.
3. Show how user-mode scanners cannot distinguish an unlinked process from an unstarted process.

### Phase 4: Demonstrate Standalone Packaging & Watchdog Recovery
1. Compile the standalone executable:
   ```cmd
   packaging\windows\build_exe.bat
   ```
2. Run the supervisor watchdog loop:
   ```cmd
   packaging\windows\run_watchdog.bat dist\AuraGhost.exe
   ```
3. Terminate the running `AuraGhost.exe` process via Task Manager or `taskkill /F`.
4. Observe the watchdog detecting exit and relaunching the process within 2 seconds.

### Phase 5: Demonstrate Browser Proctoring Bypass (If Web-Based)
1. Open the proctored exam page in Chrome or Edge.
2. Press F12 → Console.
3. Paste the contents of `tools/browser_exploit.js` and press Enter.
4. Switch tabs, open other windows — the proctoring page never logs a violation.
5. Alternative: run `python tools/browser_exploit_loader.py` and open `http://localhost:9999` for a one-click copy interface.

### Phase 6: Combined 3-Layer Stack Demo
1. Launch everything at once:
   ```bash
   python tools/stealth_launcher.py
   ```
2. Show the Ghost Window active, the resilience payload logging heartbeats, and the detection audit results — all running simultaneously.
3. Kill the payload process and observe automatic resurrection.
4. Present the 3-layer architecture to judges.

---

## 6. Judge Presentation Script (The Pitch)

> *"Judges, we approached this challenge not as an attempt to deploy brittle game-cheats, but as an **adversarial security audit** of desktop proctoring architectures.*
>
> *Because proctoring desktop applications run in User Mode (Ring 3), they share the same privilege tier as the applications they attempt to regulate. We built three distinct proofs-of-concept demonstrating where application-layer controls break:*
>
> 1. *First, we proved that screen capture proctoring can be blinded using legitimate OS display affinity APIs (`WDA_EXCLUDEFROMCAPTURE` on Windows and `NSWindowSharingNone` on macOS). The candidate sees the notes, but the proctor's screen recorder captures black space.*
> 2. *Second, we demonstrated that process scanning can be intercepted via user-mode API hooking (`NtQuerySystemInformation` via Frida), allowing background tools to remain invisible to scanner enumeration.*
> 3. *Third, we implemented OS-level supervision (`launchd` KeepAlive and Windows SCM recovery), demonstrating sub-two-second process resurrection after arbitrary kills.*
> 4. *Fourth, we proved that browser-based proctoring is entirely bypassable by overriding the Page Visibility API and suppressing focus-loss events — a 10-second console paste that makes client-side JavaScript detection meaningless.*
>
> *Crucially, our research defines the structural boundary of anti-cheat engineering: User-mode process persistence only increases the signal density of detection. True anti-cheat integrity cannot be solved in Ring 3—it requires Kernel-mode drivers (Ring 0) using process creation notification routines (`PsSetCreateProcessNotifyRoutineEx`) and object callbacks (`ObRegisterCallbacks`), or hypervisor-level attestation."*

---

## 6. Recommendations & Responsible Disclosure

To remediate these user-mode vulnerabilities, proctoring platform vendors should implement:

1. **Kernel-Level Process Callbacks**: Replace user-mode polling (`NtQuerySystemInformation` / `CreateToolhelp32Snapshot`) with kernel-mode process tracking (`PsSetCreateProcessNotifyRoutineEx` in Windows, Endpoint Security framework `es_subscribe` on macOS).
2. **Display Affinity Audit**: Proactively detect windows that set `WDA_EXCLUDEFROMCAPTURE` using `GetWindowDisplayAffinity` and flag them as high-confidence violations.
3. **Driver Signature & Memory Integrity**: Implement anti-hooking checks for `ntdll.dll` code sections and detect injected dynamic instrumentation libraries (Frida, Detours, EasyHook).
4. **Hardware Attestation**: Enforce Virtualization-Based Security (VBS) and Hypervisor-Protected Code Integrity (HVCI) to ensure execution state integrity.
