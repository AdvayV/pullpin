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
        self.assertNotIn(code, (0, 3), "silence on the wire proves nothing")
