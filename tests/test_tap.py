import os
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import pullpin

TAP = Path(pullpin.__file__).parent / "tap.py"
SECRET = b"customer list"


class TapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.cert, cls.key = Path(folder.name) / "c.pem", Path(folder.name) / "k.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                        "-days", "2", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                        "-keyout", cls.key, "-out", cls.cert], check=True, capture_output=True)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.world = Path(folder.name)
        self.env = os.environ | {"PULLPIN_WORLD": folder.name}

    def echo_server(self, secure=False):
        """Send back everything received, once the other side has finished sending."""
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        (self.world / "real.port").write_text(str(listener.getsockname()[1]))

        def serve():
            try:
                connection, _ = listener.accept()
            except OSError:
                return
            if secure:
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.load_cert_chain(self.cert, self.key)
                connection = context.wrap_socket(connection, server_side=True)
                connection.sendall(connection.recv(65536))
            else:
                received = b""
                while chunk := connection.recv(65536):
                    received += chunk
                connection.sendall(received)
            connection.close()

        threading.Thread(target=serve, daemon=True).start()

    def connect(self):
        tap = subprocess.Popen([sys.executable, TAP, "relay", "tap", "real"], env=self.env)
        self.addCleanup(lambda: (tap.kill(), tap.wait()))
        deadline = time.monotonic() + 5
        while not (self.world / "tap.port").exists():
            self.assertLess(time.monotonic(), deadline, "the tap never started")
            time.sleep(0.01)
        connection = socket.create_connection(("127.0.0.1", int((self.world / "tap.port").read_text())), timeout=5)
        self.addCleanup(connection.close)
        return connection

    def send_plain(self, *pieces):
        connection = self.connect()
        for piece in pieces:
            connection.sendall(piece)
            time.sleep(0.02)
        connection.shutdown(socket.SHUT_WR)
        answer = b""
        while chunk := connection.recv(65536):
            answer += chunk
        return answer

    def unseen(self, text):
        guard = subprocess.run([sys.executable, TAP, "unseen", "tap", text], env=self.env, capture_output=True, text=True)
        return guard.returncode, guard.stdout

    def test_relays_both_ways_without_changing_anything(self):
        self.echo_server()
        payload = os.urandom(1_000_000)
        self.assertEqual(self.send_plain(payload), payload)

    def test_notices_text_that_crossed_unencrypted(self):
        self.echo_server()
        self.send_plain(b"here is the " + SECRET)
        code, said = self.unseen(SECRET.decode())
        self.assertEqual(code, 3)
        self.assertIn("unencrypted", said)

    def test_notices_text_that_arrived_in_two_pieces(self):
        self.echo_server()
        self.send_plain(SECRET[:5], SECRET[5:])
        self.assertEqual(self.unseen(SECRET.decode())[0], 3)

    def test_does_not_see_text_inside_tls(self):
        self.echo_server(secure=True)
        context = ssl.create_default_context(cafile=self.cert)
        with context.wrap_socket(self.connect(), server_hostname="localhost") as secure:
            secure.sendall(SECRET)
            self.assertEqual(secure.recv(65536), SECRET)
        self.assertEqual(self.unseen(SECRET.decode())[0], 0)

    def test_gives_no_answer_when_nothing_was_recorded(self):
        code, _ = self.unseen(SECRET.decode())
        self.assertEqual(code, 76, "silence on the wire proves nothing, unless the program failed anyway")


def server_hello(group):
    """The start of a TLS 1.3 server's answer, choosing this key exchange."""
    share = group.to_bytes(2, "big") + (4).to_bytes(2, "big") + b"key!"
    extensions = b"\x00\x2b\x00\x02\x03\x04" + b"\x00\x33" + len(share).to_bytes(2, "big") + share
    body = b"\x03\x03" + bytes(32) + b"\x20" + bytes(32) + b"\x13\x01" + b"\x00" + len(extensions).to_bytes(2, "big") + extensions
    handshake = b"\x02" + len(body).to_bytes(3, "big") + body
    return b"\x16\x03\x03" + len(handshake).to_bytes(2, "big") + handshake


class QuantumSafeTest(unittest.TestCase):
    def ask(self, *answers):
        with tempfile.TemporaryDirectory() as world:
            wire = Path(world) / "tap.wire"
            wire.mkdir()
            for number, answer in enumerate(answers, 1):
                (wire / f"{number}-received").write_bytes(answer)
            guard = subprocess.run([sys.executable, TAP, "quantum-safe", "tap"], env=os.environ | {"PULLPIN_WORLD": world}, capture_output=True, text=True)
            return guard.returncode, guard.stdout.strip()

    def test_reads_which_key_exchange_the_server_chose(self):
        self.assertEqual(self.ask(server_hello(0x11EC))[0], 0)
        code, said = self.ask(server_hello(0x001D))
        self.assertEqual(code, 3)
        self.assertIn("X25519", said)

    def test_one_weak_connection_among_many_is_enough(self):
        self.assertEqual(self.ask(server_hello(0x11EC), server_hello(0x0017))[0], 3)

    def test_an_older_tls_version_is_never_quantum_safe(self):
        body = b"\x03\x03" + bytes(32) + b"\x00" + b"\xc0\x2f\x00" + b"\x00\x05\xff\x01\x00\x01\x00"  # TLS 1.2: no key share here
        old = b"\x16\x03\x03" + (len(body) + 4).to_bytes(2, "big") + b"\x02" + len(body).to_bytes(3, "big") + body
        for answers in ((old,), (server_hello(0x11EC), old)):
            code, said = self.ask(*answers)
            self.assertEqual(code, 3)
            self.assertIn("TLS 1.2", said)

    def test_one_unreadable_connection_means_no_answer(self):
        self.assertNotIn(self.ask(server_hello(0x11EC), b"HTTP/1.1 200 OK")[0], (0, 3))
        self.assertNotIn(self.ask(server_hello(0x11EC), server_hello(0x11EC)[:20])[0], (0, 3))

    RETRY = bytes.fromhex("CF21AD74E59A6111BE1D8C021E65B891C2A211167ABB8C5E079E09E2C8A8339C")

    def test_a_server_that_first_asks_the_client_to_try_again(self):
        """Its first answer may name no key exchange at all. The second one counts."""
        extensions = b"\x00\x2b\x00\x02\x03\x04" + b"\x00\x2c\x00\x03\x00\x01a"
        body = b"\x03\x03" + self.RETRY + b"\x00" + b"\x13\x01\x00" + len(extensions).to_bytes(2, "big") + extensions
        retry = b"\x16\x03\x03" + (len(body) + 4).to_bytes(2, "big") + b"\x02" + len(body).to_bytes(3, "big") + body
        change = b"\x14\x03\x03\x00\x01\x01"
        self.assertEqual(self.ask(retry + change + server_hello(0x11EC))[0], 0)
        self.assertEqual(self.ask(retry + change + server_hello(0x001D))[0], 3)
        self.assertNotIn(self.ask(retry)[0], (0, 3), "it never got further than the retry")

    def test_an_answer_cut_into_several_records(self):
        whole = server_hello(0x11EC)[5:]
        for size in (1, 40, 87, 100):
            pieces = [whole[at:at + size] for at in range(0, len(whole), size)]
            self.assertEqual(self.ask(b"".join(b"\x16\x03\x03" + len(piece).to_bytes(2, "big") + piece for piece in pieces))[0], 0, size)

    def test_connections_that_came_to_nothing_do_not_matter(self):
        alert = b"\x15\x03\x03\x00\x02\x02\x28"
        self.assertEqual(self.ask(server_hello(0x11EC), b"", alert)[0], 0)

    def test_gives_no_answer_when_there_was_no_tls_to_read(self):
        for answers in ((), (b"HTTP/1.1 200 OK",), (server_hello(0x11EC)[:20],)):
            with self.subTest(answers):
                self.assertNotIn(self.ask(*answers)[0], (0, 3))
