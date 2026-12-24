"""A wire tap: pass traffic along unchanged and keep a copy of it.

  tap.py relay NAME TARGET    listen, and pass everything to the service called TARGET
  tap.py unseen NAME TEXT     guard: did TEXT stay hidden from anyone watching the wire?
  tap.py quantum-safe NAME    guard: did every TLS connection use a post-quantum key exchange?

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


# The number a TLS 1.3 server uses to name the key exchange it chose.
POST_QUANTUM = {0x11EB, 0x11EC, 0x11ED, 0x0200, 0x0201, 0x0202}  # the first three are paired with a classic one
CLASSIC = {0x0017: "P-256", 0x0018: "P-384", 0x0019: "P-521", 0x001D: "X25519", 0x001E: "X448"}


def quantum_safe(name: str) -> int:
    answers = [path.read_bytes() for path in sorted((WORLD / f"{name}.wire").glob("*-received"))]
    chosen = [group for group in map(chosen_group, answers) if group is not None]
    if not chosen:
        print("no TLS 1.3 connection was seen, so there is nothing to judge")
        return 1
    weak = [group for group in chosen if group not in POST_QUANTUM]
    if weak:
        print(f"the key exchange was only {CLASSIC.get(weak[0], hex(weak[0]))}: recorded traffic could be unlocked later")
        return 3
    return 0


def chosen_group(answer: bytes) -> int | None:
    """Read the key exchange from the start of a server's answer, which is never encrypted."""
    try:
        if answer[0] != 22 or answer[5] != 2:  # a handshake record that holds a ServerHello
            return None
        at = 5 + 4 + 2 + 32  # past the headers, the version and the random bytes
        at += 1 + answer[at]  # the session id
        at += 2 + 1  # the cipher and the compression
        end = at + 2 + int.from_bytes(answer[at:at + 2], "big")
        at += 2
        while at < end:
            kind, length = int.from_bytes(answer[at:at + 2], "big"), int.from_bytes(answer[at + 2:at + 4], "big")
            if kind == 0x33:  # key_share
                return int.from_bytes(answer[at + 4:at + 6], "big") if at + 6 <= len(answer) else None
            at += 4 + length
    except IndexError:
        pass  # cut off in the middle
    return None


if __name__ == "__main__":
    command, *arguments = sys.argv[1:]
    sys.exit({"relay": relay, "unseen": unseen, "quantum-safe": quantum_safe}[command](*arguments))
