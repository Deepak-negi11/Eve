#!/usr/bin/env python3
"""Dual-Process Mutual Keep-Alive Watchdog.

Demonstrates the user-mode mutual keep-alive architecture discussed in competition.md:
Two user processes (Worker A and Guardian B) monitor each other. When either dies,
the survivor immediately respawns the missing counterpart.

Also demonstrates the structural vulnerability of pure user-mode keep-alive:
If both processes are scanned and terminated simultaneously by an OS-level
anti-cheat scanner, the mutual supervision chain breaks.
"""

import argparse
import os
import signal
import subprocess
import sys
import time

DEFAULT_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "watchdog.log")


def log_event(log_path: str, role: str, msg: str):
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    line = f"{now} | pid={os.getpid()} | role={role} | {msg}\n"
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(line)
        f.flush()
        os.fsync(f.fileno())


def is_process_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def run_mutual_peer(role: str, peer_pid: int, log_path: str, poll_interval: float = 1.0):
    log_event(log_path, role, f"STARTED (watching peer_pid={peer_pid})")

    def handle_term(sig, frame):
        log_event(log_path, role, f"EXITED: Terminated by signal {sig}")
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_term)
    signal.signal(signal.SIGINT, handle_term)

    current_peer_pid = peer_pid

    while True:
        log_event(log_path, role, "heartbeat")

        if current_peer_pid and not is_process_running(current_peer_pid):
            log_event(log_path, role, f"PEER_DEAD: Detected PID {current_peer_pid} died! Respawning peer...")
            # Spawn peer again
            other_role = "guardian" if role == "worker" else "worker"
            cmd = [
                sys.executable,
                os.path.abspath(__file__),
                "--role", other_role,
                "--peer-pid", str(os.getpid()),
                "--log", log_path,
                "--interval", str(poll_interval),
            ]
            new_proc = subprocess.Popen(cmd)
            current_peer_pid = new_proc.pid
            log_event(log_path, role, f"RESPAWNED_PEER: New {other_role} PID is {current_peer_pid}")

        time.sleep(poll_interval)


def spawn_pair(log_path: str, poll_interval: float = 1.0):
    """Entry point: starts Worker and Guardian as mutually monitoring siblings."""
    log_event(log_path, "coordinator", "Initializing dual-process mutual keep-alive pair...")

    # Start Worker
    worker_cmd = [
        sys.executable,
        os.path.abspath(__file__),
        "--role", "worker",
        "--peer-pid", "0",
        "--log", log_path,
        "--interval", str(poll_interval),
    ]
    worker = subprocess.Popen(worker_cmd)
    log_event(log_path, "coordinator", f"Spawned Worker PID={worker.pid}")

    # Start Guardian watching Worker
    guardian_cmd = [
        sys.executable,
        os.path.abspath(__file__),
        "--role", "guardian",
        "--peer-pid", str(worker.pid),
        "--log", log_path,
        "--interval", str(poll_interval),
    ]
    guardian = subprocess.Popen(guardian_cmd)
    log_event(log_path, "coordinator", f"Spawned Guardian PID={guardian.pid}")

    print(f"✅ Mutual keep-alive pair active:")
    print(f"   • Worker PID:   {worker.pid}")
    print(f"   • Guardian PID: {guardian.pid}")
    print(f"   • Log:          {log_path}")
    print(f"\nTo test single-process recovery:")
    print(f"   kill -9 {worker.pid}   (Guardian will immediately resurrect Worker)")
    print(f"\nTo test simultaneous termination vulnerability:")
    print(f"   kill -9 {worker.pid} {guardian.pid}   (Both die, ending supervision chain)")


def main():
    parser = argparse.ArgumentParser(description="Dual-Process Mutual Keep-Alive Watchdog Demo.")
    parser.add_argument("--role", choices=["coordinator", "worker", "guardian"], default="coordinator")
    parser.add_argument("--peer-pid", type=int, default=0, help="PID of peer process to supervise")
    parser.add_argument("--log", default=DEFAULT_LOG, help="Log file path")
    parser.add_argument("--interval", type=float, default=1.0, help="Supervision polling interval in seconds")
    args = parser.parse_args()

    if args.role == "coordinator":
        spawn_pair(args.log, args.interval)
    else:
        run_mutual_peer(args.role, args.peer_pid, args.log, args.interval)


if __name__ == "__main__":
    main()
