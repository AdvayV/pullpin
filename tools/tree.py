"""Stop a program together with everything it started, also what runs in a session of its own."""

import os
import signal
import subprocess
import time


def descendants(pid: int) -> list[int]:
    children: dict[int, list[int]] = {}
    for line in subprocess.run(["ps", "-Ao", "pid=,ppid="], capture_output=True, text=True).stdout.splitlines():
        child, parent = map(int, line.split())
        children.setdefault(parent, []).append(child)
    found, look = [], [pid]
    while look:
        found += (more := children.get(look.pop(), []))
        look += more
    return found


def stop_tree(process: subprocess.Popen) -> None:
    """Ask first: PostgreSQL, for one, leaves shared memory behind if it is killed."""
    everything = [process.pid, *descendants(process.pid)]  # look before the parents are gone
    for number, patience in ((signal.SIGTERM, 5), (signal.SIGKILL, 0)):
        for pid in everything:
            try:
                os.kill(pid, number)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + patience
        while time.monotonic() < deadline and process.poll() is None:
            time.sleep(0.05)
    process.wait()
