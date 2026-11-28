#!/usr/bin/env python3
"""Resilient background heartbeat payload for security & keep-alive demonstrations.

Logs periodic heartbeats (timestamp, PID, status) to a persistent log file,
flushing immediately with os.fsync so no records are lost on sudden process termination.
Used in conjunction with observe.py and OS-level service managers (macOS launchd,
Windows SCM) to demonstrate process lifecycle, termination gaps, and resurrection latency.
"""

import argparse
import datetime
import os
import signal
import sys
import time

DEFAULT_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "payload.log")


def get_timestamp() -> str:
    return datetime.datetime.now().isoformat()


def write_log(log_path: str, message: str) -> None:
    line = f"{get_timestamp()} | pid={os.getpid()} | {message}\n"
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
    except OSError as err:
        sys.stderr.write(f"Failed to write log: {err}\n")


def setup_signal_handlers(log_path: str) -> None:
    def handle_signal(sig, frame):
        sig_name = signal.Signals(sig).name if hasattr(signal, "Signals") else str(sig)
        write_log(log_path, f"SIGNAL_RECEIVED: {sig_name}")
        write_log(log_path, f"EXITED: Terminated by {sig_name}")
        sys.exit(0)

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, handle_signal)
        except (ValueError, AttributeError):
            pass


def run_payload(log_path: str, interval: float = 2.0, max_ticks: int = 0) -> None:
    setup_signal_handlers(log_path)
    write_log(log_path, f"STARTED (platform={sys.platform}, ppid={os.getppid()})")

    ticks = 0
    try:
        while True:
            write_log(log_path, "alive")
            ticks += 1
            if max_ticks > 0 and ticks >= max_ticks:
                write_log(log_path, f"STOPPED (reached max_ticks={max_ticks})")
                break
            time.sleep(interval)
    except KeyboardInterrupt:
        write_log(log_path, "STOPPED (KeyboardInterrupt)")
    except Exception as exc:
        write_log(log_path, f"CRASHED: {exc}")
        raise


def main():
    parser = argparse.ArgumentParser(description="Resilient heartbeat logger for process persistence demos.")
    parser.add_argument("--log", default=DEFAULT_LOG, help=f"Path to log file (default: {DEFAULT_LOG})")
    parser.add_argument("--interval", type=float, default=2.0, help="Heartbeat interval in seconds (default: 2.0)")
    parser.add_argument("--max-ticks", type=int, default=0, help="Exit after N ticks (0 = infinite)")
    args = parser.parse_args()

    run_payload(args.log, args.interval, args.max_ticks)


if __name__ == "__main__":
    main()
