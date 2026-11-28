#!/usr/bin/env python3
"""Live console observer for process resilience and keep-alive demonstrations.

Tails payload.log in real-time, parsing heartbeats, tracking process lifetimes,
calculating termination-to-resurrection latency, and displaying a live visual table
for presentation to evaluators and judges.
"""

import argparse
import datetime
import os
import re
import sys
import time
from typing import Dict, List, Optional, Tuple

DEFAULT_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "payload.log")

# ANSI color escape codes
CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"


class ProcessTracker:
    def __init__(self):
        self.pids_seen: List[str] = []
        self.last_seen_per_pid: Dict[str, datetime.datetime] = {}
        self.first_seen_per_pid: Dict[str, datetime.datetime] = {}
        self.current_pid: Optional[str] = None
        self.resurrections: int = 0
        self.last_death_time: Optional[datetime.datetime] = None

    def parse_line(self, line: str) -> Optional[Tuple[str, str, str, Optional[float]]]:
        """Parse 'TIMESTAMP | pid=PID | EVENT' and compute latency/duration metrics."""
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 3:
            return None

        ts_str = parts[0]
        pid_match = re.search(r"pid=(\d+)", parts[1])
        pid = pid_match.group(1) if pid_match else parts[1]
        event = "|".join(parts[2:]).strip()

        try:
            ts = datetime.datetime.fromisoformat(ts_str)
        except ValueError:
            ts = datetime.datetime.now()

        resurrection_latency: Optional[float] = None

        if "STARTED" in event:
            if pid not in self.pids_seen:
                self.pids_seen.append(pid)
            self.first_seen_per_pid[pid] = ts

            if self.current_pid and self.current_pid != pid:
                self.resurrections += 1
                # Calculate time between last death or last heartbeat of old PID and new start
                last_time = self.last_death_time or self.last_seen_per_pid.get(self.current_pid, ts)
                resurrection_latency = max(0.0, (ts - last_time).total_seconds())

            self.current_pid = pid

        if "EXITED" in event or "SIGNAL_RECEIVED" in event or "CRASHED" in event:
            self.last_death_time = ts

        self.last_seen_per_pid[pid] = ts
        return ts_str, pid, event, resurrection_latency


def format_row(ts: str, pid: str, event: str, latency: Optional[float] = None) -> str:
    color = RESET
    badge = ""

    if "STARTED" in event:
        color = GREEN + BOLD
        badge = "  [RELAUNCH]" if latency is not None else "  [INITIAL]"
    elif "alive" in event:
        color = CYAN
    elif "EXITED" in event or "CRASHED" in event or "SIGNAL" in event:
        color = RED + BOLD
        badge = "  [TERMINATED]"
    elif "STOPPED" in event:
        color = YELLOW

    latency_str = f"(resurrected in {latency:.2f}s)" if latency is not None else ""
    return f"{DIM}{ts:<26}{RESET} {BOLD}{pid:<8}{RESET} {color}{event:<30}{badge} {YELLOW}{latency_str}{RESET}"


def print_header(log_path: str):
    print(f"\n{BOLD}{CYAN}══════════════════════════════════════════════════════════════════════════════════{RESET}")
    print(f"{BOLD} 🛰️  PROCESS RESILIENCE & OS-LEVEL KEEP-ALIVE MONITOR{RESET}")
    print(f" Log File: {log_path}")
    print(f"{BOLD}{CYAN}══════════════════════════════════════════════════════════════════════════════════{RESET}")
    print(f"{BOLD}{'TIMESTAMP':<26} {'PID':<8} {'EVENT / STATUS':<30} METRICS{RESET}")
    print(f"{DIM}{'─' * 82}{RESET}")


def tail_log(log_path: str, follow: bool = True):
    tracker = ProcessTracker()
    print_header(log_path)

    last_size = 0
    try:
        while True:
            if os.path.exists(log_path):
                current_size = os.path.getsize(log_path)
                if current_size < last_size:
                    # File was truncated or rotated
                    last_size = 0

                if current_size > last_size:
                    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                        f.seek(last_size)
                        new_content = f.read()
                        last_size = f.tell()

                    for line in new_content.strip().splitlines():
                        if not line.strip():
                            continue
                        parsed = tracker.parse_line(line)
                        if parsed:
                            ts, pid, event, latency = parsed
                            print(format_row(ts, pid, event, latency))

            if not follow:
                break
            time.sleep(0.5)

    except KeyboardInterrupt:
        print(f"\n{BOLD}{YELLOW}Monitor stopped.{RESET}")
        print(f"Total Unique PIDs Observed: {len(tracker.pids_seen)}")
        print(f"Total Resurrections: {tracker.resurrections}")


def main():
    parser = argparse.ArgumentParser(description="Live monitor for process resilience and keepalive demonstrations.")
    parser.add_argument("--log", default=DEFAULT_LOG, help=f"Log file to observe (default: {DEFAULT_LOG})")
    parser.add_argument("--once", action="store_true", help="Print existing log and exit immediately without following")
    args = parser.parse_args()

    tail_log(args.log, follow=not args.once)


if __name__ == "__main__":
    main()
