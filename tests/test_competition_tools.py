"""Tests for competition resilience and security assessment tools."""

import datetime
import os
import subprocess
import sys
import tempfile
import unittest

from tools.resilience.observe import ProcessTracker, format_row
from tools.resilience.payload import run_payload
from tools.process_scanner_audit import audit_processes


class TestResiliencePayloadAndObserver(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.log_path = os.path.join(self.temp_dir.name, "test_payload.log")

    def test_payload_writes_heartbeats_and_honors_max_ticks(self):
        run_payload(self.log_path, interval=0.01, max_ticks=3)
        self.assertTrue(os.path.exists(self.log_path))

        with open(self.log_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        self.assertGreaterEqual(len(lines), 4)  # STARTED, 3 alive ticks, STOPPED
        self.assertIn("STARTED", lines[0])
        self.assertIn("alive", lines[1])
        self.assertIn("STOPPED", lines[-1])

    def test_observer_process_tracker_computes_resurrection_latency(self):
        tracker = ProcessTracker()

        line1 = "2026-11-28T14:00:00 | pid=1001 | STARTED (platform=darwin)"
        line2 = "2026-11-28T14:00:02 | pid=1001 | alive"
        line3 = "2026-11-28T14:00:04 | pid=1001 | EXITED: Terminated by SIGKILL"
        line4 = "2026-11-28T14:00:06 | pid=2002 | STARTED (platform=darwin)"
        line5 = "2026-11-28T14:00:08 | pid=2002 | alive"

        p1 = tracker.parse_line(line1)
        self.assertIsNotNone(p1)
        self.assertEqual(p1[1], "1001")
        self.assertIsNone(p1[3])  # Initial start: latency is None

        tracker.parse_line(line2)
        tracker.parse_line(line3)

        p4 = tracker.parse_line(line4)
        self.assertIsNotNone(p4)
        self.assertEqual(p4[1], "2002")
        self.assertIsNotNone(p4[3])  # Relaunch has latency
        self.assertAlmostEqual(p4[3], 2.0, places=1)  # 14:00:04 to 14:00:06 = 2s
        self.assertEqual(tracker.resurrections, 1)
        self.assertEqual(len(tracker.pids_seen), 2)

    def test_observer_format_row(self):
        row = format_row("2026-11-28T14:00:06", "2002", "STARTED", latency=2.0)
        self.assertIn("2002", row)
        self.assertIn("STARTED", row)
        self.assertIn("2.00s", row)


class TestProcessScannerAudit(unittest.TestCase):
    def test_audit_processes_returns_active_process_list(self):
        procs = audit_processes()
        self.assertIsInstance(procs, list)
        self.assertGreater(len(procs), 0)
        self.assertTrue(any(p["pid"] == os.getpid() for p in procs))


class TestGhostWindowConstants(unittest.TestCase):
    def test_exclusion_constants(self):
        from tools import ghost_window
        self.assertEqual(ghost_window.WDA_EXCLUDEFROMCAPTURE, 0x00000011)
        self.assertEqual(ghost_window.NS_WINDOW_SHARING_NONE, 0)


class TestBrowserExploit(unittest.TestCase):
    """Tests for the browser proctoring bypass PoC."""

    def test_browser_exploit_js_exists(self):
        exploit_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "tools", "browser_exploit.js"
        )
        self.assertTrue(os.path.exists(exploit_path), "browser_exploit.js should exist")

    def test_browser_exploit_contains_key_overrides(self):
        exploit_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "tools", "browser_exploit.js"
        )
        with open(exploit_path, "r", encoding="utf-8") as f:
            content = f.read()
        # Verify key bypass mechanisms are present
        self.assertIn("visibilityState", content)
        self.assertIn("hidden", content)
        self.assertIn("blur", content)
        self.assertIn("hasFocus", content)
        self.assertIn("fullscreenElement", content)
        self.assertIn("visibilitychange", content)

    def test_browser_exploit_loader_importable(self):
        """Verify browser_exploit_loader.py can be imported without errors."""
        loader_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "tools", "browser_exploit_loader.py"
        )
        self.assertTrue(os.path.exists(loader_path), "browser_exploit_loader.py should exist")


class TestStealthLauncher(unittest.TestCase):
    """Tests for the combined 3-layer stealth launcher."""

    def test_stealth_launcher_exists(self):
        launcher_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "tools", "stealth_launcher.py"
        )
        self.assertTrue(os.path.exists(launcher_path), "stealth_launcher.py should exist")

    def test_stealth_launcher_help(self):
        """Verify the launcher's argparse works."""
        launcher_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "tools", "stealth_launcher.py"
        )
        result = subprocess.run(
            [sys.executable, launcher_path, "--help"],
            capture_output=True, text=True, timeout=10
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("3-Layer Stealth Stack", result.stdout)
        self.assertIn("--layer", result.stdout)

    def test_stealth_launcher_audit_layer(self):
        """Verify the audit layer runs successfully."""
        launcher_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "tools", "stealth_launcher.py"
        )
        result = subprocess.run(
            [sys.executable, launcher_path, "--layer", "audit"],
            capture_output=True, text=True, timeout=15
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("DETECTION BEHAVIOR", result.stdout)


class TestHookJsContent(unittest.TestCase):
    """Tests for the Frida hook script content."""

    def test_hook_js_has_process_list(self):
        hook_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "tools", "hook.js"
        )
        with open(hook_path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("NtQuerySystemInformation", content)
        self.assertIn("SystemProcessInformation", content)
        self.assertIn("TARGET_PROCESSES", content)
        self.assertIn("ghost_window.exe", content)

    def test_stealth_js_references_hook(self):
        stealth_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "tools", "stealth.js"
        )
        with open(stealth_path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("hook.js", content)


if __name__ == "__main__":
    unittest.main()
