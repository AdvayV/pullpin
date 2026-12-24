"""Stop a program together with everything it started, also what runs in a session of its own."""

import contextlib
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
    for number, patience in ((signal.SIGTERM, 5), (signal.SIGKILL, 1)):
        for pid in everything:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, number)
        deadline = time.monotonic() + patience
        while everything and time.monotonic() < deadline:
            process.poll()  # collect the program itself, or it counts as still there
            everything = [pid for pid in everything if is_running(pid)]
            time.sleep(0.05)
    process.wait()


def is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
