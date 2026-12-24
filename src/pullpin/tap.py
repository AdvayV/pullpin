"""A wire tap: pass traffic along unchanged and keep a copy of it.

  tap.py relay NAME TARGET    listen, and pass everything to the service called TARGET
  tap.py unseen NAME TEXT     guard: did TEXT stay hidden from anyone watching the wire?

This file runs on its own, outside the package, so it imports nothing from Pullpin.
"""

import itertools
import os
import socket
import sys
import threading
from pathlib import Path

WORLD = Path(os.environ.get("PULLPIN_WORLD", "."))


def relay(name: str, target: str) -> None:
    recordings = WORLD / f"{name}.wire"
    recordings.mkdir()
    listener = socket.create_server(("127.0.0.1", 0))
    port_file = WORLD / f"{name}.port"
    port_file.with_suffix(".tmp").write_text(str(listener.getsockname()[1]))
    port_file.with_suffix(".tmp").rename(port_file)

    for number in itertools.count(1):
        client, _ = listener.accept()
        try:
            server = socket.create_connection(("127.0.0.1", int((WORLD / f"{target}.port").read_text())))
        except OSError:
            client.close()  # the service is down, so the caller should see that too
            continue
        # One file per direction, so text split across packets is still found whole.
        threading.Thread(target=copy, args=(client, server, recordings / f"{number}-sent"), daemon=True).start()
        threading.Thread(target=copy, args=(server, client, recordings / f"{number}-received"), daemon=True).start()


def copy(source: socket.socket, destination: socket.socket, recording: Path) -> None:
    with recording.open("wb", buffering=0) as record:
        try:
            while chunk := source.recv(65536):
                record.write(chunk)
                destination.sendall(chunk)
            destination.shutdown(socket.SHUT_WR)
        except OSError:
            for side in (source, destination):  # one side vanished: end both
                try:
                    side.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass


def unseen(name: str, text: str) -> int:
    recordings = [path.read_bytes() for path in sorted((WORLD / f"{name}.wire").glob("*"))]
    if not any(recordings):
        print("nothing crossed the wire, so there is nothing to judge")
        return 1
    if any(text.encode() in recording for recording in recordings):
        print(f"'{text}' crossed the wire unencrypted")
        return 3
    return 0


if __name__ == "__main__":
    command, *arguments = sys.argv[1:]
    sys.exit({"relay": relay, "unseen": unseen}[command](*arguments))
