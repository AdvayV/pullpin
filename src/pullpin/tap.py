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


NOTHING = 76  # "nothing happened here": see docs/WRITE_A_DRILL.md


def unseen(name: str, text: str) -> int:
    recordings = [path.read_bytes() for path in sorted((WORLD / f"{name}.wire").glob("*"))]
    if not any(recordings):
        print("nothing crossed the wire, so there is nothing to judge")
        return NOTHING
    if any(text.encode() in recording for recording in recordings):
        print(f"'{text}' crossed the wire unencrypted")
        return 3
    return 0


# The number a TLS 1.3 server uses to name the key exchange it chose.
POST_QUANTUM = {0x11EB, 0x11EC, 0x11ED, 0x0200, 0x0201, 0x0202}  # the first three are paired with a classic one
CLASSIC = {0x0017: "P-256", 0x0018: "P-384", 0x0019: "P-521", 0x001D: "X25519", 0x001E: "X448"}


def quantum_safe(name: str) -> int:
    answers = [path.read_bytes() for path in sorted((WORLD / f"{name}.wire").glob("*-received"))]
    chosen = [key_exchange(answer) for answer in answers if answer and answer[0] != ALERT]  # those came to nothing
    if not chosen:
        print("no TLS connection was seen, so there is nothing to judge")
        return NOTHING
    weak = [found for found in chosen if isinstance(found, str) or found is not None and found not in POST_QUANTUM]
    if weak:
        method = weak[0] if isinstance(weak[0], str) else CLASSIC.get(weak[0], hex(weak[0]))
        print(f"the key exchange was only {method}: recorded traffic could be unlocked later")
        return 3
    if None in chosen:
        print("one connection could not be read, so there is no answer")
        return 1
    return 0


ALERT, CHANGE, HANDSHAKE = 21, 20, 22  # kinds of TLS records. An alert is a refusal: no connection was made
SERVER_HELLO = 2
# The random bytes that mean "try again" instead of a real answer (RFC 8446).
RETRY = bytes.fromhex("CF21AD74E59A6111BE1D8C021E65B891C2A211167ABB8C5E079E09E2C8A8339C")


def key_exchange(answer: bytes) -> int | str | None:
    """Read it from the start of a server's answer, which is never encrypted: its number, words
    for an older TLS that has no post-quantum key exchange at all, or None if this can't be read."""
    said = unencrypted(answer)
    while len(said) >= 4 and said[0] == SERVER_HELLO:
        length = int.from_bytes(said[1:4], "big")
        hello, said = said[4:4 + length], said[4 + length:]
        try:
            at = 2 + 32  # past the version and the random bytes
            at += 1 + hello[at] + 2 + 1  # the session id, the cipher and the compression
            end = at + 2 + int.from_bytes(hello[at:at + 2], "big") if at < length else at
            if len(hello) < length or end > length:
                return None  # cut off in the middle
            at += 2
            while at < end:
                kind, size = int.from_bytes(hello[at:at + 2], "big"), int.from_bytes(hello[at + 2:at + 4], "big")
                if kind == 0x33:  # key_share, which only TLS 1.3 has
                    return int.from_bytes(hello[at + 4:at + 6], "big")
                at += 4 + size
        except IndexError:
            return None
        if hello[2:34] != RETRY:
            return "the one of TLS 1.2 or older"
    return None


def unencrypted(answer: bytes) -> bytes:
    """The handshake messages at the start, put back together: one may be spread over several records."""
    said, at = b"", 0
    while at + 5 <= len(answer) and answer[at] in (HANDSHAKE, CHANGE):
        end = at + 5 + int.from_bytes(answer[at + 3:at + 5], "big")
        if answer[at] == HANDSHAKE:
            said += answer[at + 5:end]
        at = end
    return said


if __name__ == "__main__":
    command, *arguments = sys.argv[1:]
    sys.exit({"relay": relay, "unseen": unseen, "quantum-safe": quantum_safe}[command](*arguments))
