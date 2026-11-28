// hook.js - Frida script to intercept user-mode process enumeration
// Demonstrates PoC 2 from competition.md: User-Mode Process Scanner Blinding
//
// Background:
// HackerRank's desktop client runs in User Mode (Ring 3). To find unauthorized
// background applications, it invokes the native Windows API NtQuerySystemInformation
// (SystemProcessInformation = 5) in ntdll.dll.
//
// Mechanism:
// This Frida script attaches to the desktop app and hooks NtQuerySystemInformation.
// When the anti-cheat asks Windows for the process list, this hook intercepts the
// return value, iterates through the SYSTEM_PROCESS_INFORMATION singly-linked list,
// and unlinks target process names (e.g. "ghost_window.exe", "python.exe", "payload.py")
// before returning the buffer to the anti-cheat.
//
// The anti-cheat scanner receives a seemingly valid, truncated list with ZERO trace
// of the excluded processes.

const TARGET_PROCESSES = [
    "ghost_window.exe",
    "ghost.exe",
    "RuntimeBroker.exe",
    "SearchIndexer.exe",
    "svchost.exe",
    "payload.py",
    "python.exe",
    "observe.py",
    "Aura.exe",
    "AuraGhost.exe"
];

console.log("[*] Frida Process Scanner Blinder loaded.");
console.log("[*] Filtering targets:", JSON.stringify(TARGET_PROCESSES));

const NtQuerySystemInformation = Module.findExportByName('ntdll.dll', 'NtQuerySystemInformation');
const SystemProcessInformation = 5;

if (!NtQuerySystemInformation) {
    console.log("[-] NtQuerySystemInformation not found in ntdll.dll (Not running on Windows)");
} else {
    Interceptor.attach(NtQuerySystemInformation, {
        onEnter: function (args) {
            this.systemInformationClass = args[0].toInt32();
            this.systemInformation = args[1];
            this.systemInformationLength = args[2].toInt32();
            this.returnLength = args[3];
        },
        onLeave: function (retval) {
            // NTSTATUS 0 = STATUS_SUCCESS
            if (retval.toInt32() !== 0) {
                return;
            }

            // Check if query was for SystemProcessInformation (5)
            if (this.systemInformationClass === SystemProcessInformation && !this.systemInformation.isNull()) {
                let current = this.systemInformation;
                let prev = ptr(0);
                let hiddenCount = 0;

                while (!current.isNull()) {
                    // SYSTEM_PROCESS_INFORMATION layout:
                    // +0x00 NextEntryOffset (ULONG)
                    // +0x04 NumberOfThreads (ULONG)
                    // ...
                    // +0x38 ImageName.Length (USHORT)
                    // +0x3A ImageName.MaximumLength (USHORT)
                    // +0x3C / +0x40 ImageName.Buffer (PWSTR) - 64-bit alignment (+0x38 on x86, +0x40 on x64)

                    const is64Bit = Process.pointerSize === 8;
                    const nextEntryOffset = current.readU32();
                    const imageNameBufferOffset = is64Bit ? 0x40 : 0x3C;
                    const imageNameBuffer = current.add(imageNameBufferOffset).readPointer();

                    let processName = "";
                    if (!imageNameBuffer.isNull()) {
                        try {
                            processName = imageNameBuffer.readUtf16String();
                        } catch (e) {
                            processName = "";
                        }
                    }

                    let shouldHide = false;
                    for (let i = 0; i < TARGET_PROCESSES.length; i++) {
                        if (processName.toLowerCase().indexOf(TARGET_PROCESSES[i].toLowerCase()) !== -1) {
                            shouldHide = true;
                            break;
                        }
                    }

                    if (shouldHide) {
                        console.log(`[+] Intercepted scanner query. Hiding process: ${processName}`);
                        hiddenCount++;

                        if (nextEntryOffset === 0) {
                            // Last element in list: terminate previous entry
                            if (!prev.isNull()) {
                                prev.writeU32(0);
                            }
                            break;
                        } else {
                            // Unlink current entry by adjusting previous NextEntryOffset
                            if (!prev.isNull()) {
                                const prevOffset = prev.readU32();
                                prev.writeU32(prevOffset + nextEntryOffset);
                            }
                        }
                    } else {
                        prev = current;
                    }

                    if (nextEntryOffset === 0) {
                        break;
                    }
                    current = current.add(nextEntryOffset);
                }

                if (hiddenCount > 0) {
                    console.log(`[*] Process list returned to scanner with ${hiddenCount} process(es) masked.`);
                }
            }
        }
    });

    console.log("[+] Hook on NtQuerySystemInformation successfully established.");
}
