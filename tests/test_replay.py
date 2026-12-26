import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pullpin
from pullpin.mcp import Connection
from test_mcp import TOYS

HOME = Path(pullpin.__file__).parent
RELAY, REPLAY = [sys.executable, str(HOME / "relay.py")], [sys.executable, str(HOME / "replay.py")]


class ReplayTest(unittest.TestCase):
    """Record a conversation with real tools, then answer from the recording alone."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.world = Path(folder.name)
        self.env = os.environ | {"PULLPIN_WORLD": folder.name}
        with Connection([*RELAY, "toys", "--", *TOYS], self.env) as toys:
            toys.tools()
            toys.call("add", a=1, b=2)
            toys.call("shout", text="hi")
            toys.call("fail")

    def replay(self, *writes):
        return Connection([*REPLAY, "toys", str(self.world), "--writes", ",".join(writes)], self.env)

    def doubts(self):
        path = self.world / "toys.unsure"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def caught(self):
        return [json.loads(line) for line in (self.world / "toys.caught").read_text().splitlines()]

    def test_gives_the_recorded_answers_without_the_real_tools(self):
        with self.replay() as toys:
            self.assertEqual([tool["name"] for tool in toys.tools()], ["add", "fail", "shout"])
            self.assertEqual(toys.call("shout", text="hi"), ("HI", True))
            self.assertEqual(toys.call("add", b=2, a=1), ("3", True), "the order of inputs doesn't matter")
            self.assertFalse(toys.call("fail")[1])
        self.assertEqual(self.doubts(), [])

    def test_never_invents_an_answer_it_did_not_hear(self):
        with self.replay() as toys:
            said, worked = toys.call("add", a=5, b=5)
        self.assertFalse(worked)
        self.assertNotIn("10", said)
        self.assertEqual(self.doubts()[0]["tool"], "add")

    def test_a_write_is_caught_and_never_carried_out(self):
        with self.replay("shout") as toys:
            self.assertEqual(toys.call("shout", text="hi"), ("HI", True))
            _, worked = toys.call("shout", text="something new")
        self.assertTrue(worked, "the agent may go on")
        self.assertEqual([call["arguments"]["text"] for call in self.caught()], ["hi", "something new"])
        self.assertEqual(len(self.doubts()), 1, "but what follows is a guess")

    def test_marks_what_happened_after_the_first_guess(self):
        with self.replay("shout") as toys:
            toys.call("shout", text="new")
            toys.call("shout", text="hi")
        self.assertEqual([call["certain"] for call in self.caught()], [True, False])

    def test_repeated_questions_get_their_answers_in_order(self):
        calls = self.world / "toys.calls"
        same = {"tool": "add", "arguments": {"a": 9, "b": 9}, "outcome": "done"}
        calls.write_text("".join(json.dumps(same | {"said": said}) + "\n" for said in ("first", "second")))
        with self.replay() as toys:
            self.assertEqual([toys.call("add", a=9, b=9)[0] for _ in range(2)], ["first", "second"])
            self.assertEqual(self.doubts(), [])
            toys.call("add", a=9, b=9)
        self.assertEqual(len(self.doubts()), 1, "it was only heard twice")


class SealedTest(unittest.TestCase):
    """A sealed program can't use any network, so a copy can't act for real through one."""

    ANSWERS = ("import pathlib, socket, sys; there = pathlib.Path(sys.argv[1]); server = socket.create_server(('127.0.0.1', 0)); server.settimeout(5); "
               "there.with_suffix('.new').write_text(str(server.getsockname()[1])); there.with_suffix('.new').rename(there); server.accept()[0].sendall(b'answer')")

    ESCAPES = {
        "a website": "socket.create_connection(('127.0.0.1', PORT), timeout=2)",
        "a message without a connection": "socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'x', ('127.0.0.1', PORT))",
        "a message to a name": "socket.create_connection(('localhost', PORT), timeout=2)",
        "a child program": "subprocess.run([sys.executable, '-c', \"import socket; socket.create_connection(('127.0.0.1', PORT), timeout=2)\"], check=True, stderr=-3)",
    }

    def test_every_way_out_is_closed(self):
        import socket

        from pullpin.runner import sealed
        self.assertEqual(subprocess.run(sealed([sys.executable, "-c", "import socket, subprocess, sys"])).returncode, 0, "without this, the seal itself may be what fails")
        with socket.create_server(("127.0.0.1", 0)) as listener:
            port = str(listener.getsockname()[1])
            for name, code in self.ESCAPES.items():
                command = [sys.executable, "-c", "import socket, subprocess, sys; " + code.replace("PORT", port)]
                with self.subTest(name):
                    self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0, "it works when open")
                    self.assertNotEqual(subprocess.run(sealed(command), capture_output=True).returncode, 0, "and not when sealed")

    def test_nobody_outside_can_reach_a_sealed_program_either(self):
        """macOS refuses the port. On Linux the program gets one, in a small network of its own."""
        from pullpin.runner import sealed
        self.assertTrue(self.answers([sys.executable, "-c", self.ANSWERS]), "it works when open")
        self.assertFalse(self.answers(sealed([sys.executable, "-c", self.ANSWERS])), "and not when sealed")

    def answers(self, command):
        import socket
        import time
        with tempfile.TemporaryDirectory(prefix="pullpin-") as folder:
            port = Path(folder, "port")
            with subprocess.Popen([*command, port], stderr=subprocess.DEVNULL) as program:
                try:
                    deadline = time.monotonic() + 20
                    while not port.exists():
                        if program.poll() is not None or time.monotonic() > deadline:
                            return False
                        time.sleep(0.01)
                    with socket.create_connection(("127.0.0.1", int(port.read_text())), timeout=2) as line:
                        return line.recv(9) == b"answer"
                except OSError:
                    return False
                finally:
                    program.kill()

    def test_a_sealed_program_can_still_work(self):
        from pullpin.runner import sealed
        self.assertEqual(subprocess.run(sealed([sys.executable, "-c", "print(1 + 1)"]), capture_output=True, text=True).stdout, "2\n")

    def test_a_sealed_program_can_still_use_your_files(self):
        """On Linux it sees itself as "nobody". What it may read and write must stay the same."""
        from pullpin.runner import sealed
        with tempfile.TemporaryDirectory(prefix="pullpin-") as folder:
            Path(folder, "private").write_text("mine")
            Path(folder, "private").chmod(0o600)
            code = "import pathlib, sys; there = pathlib.Path(sys.argv[1]); (there / 'made').write_text((there / 'private').read_text())"
            ran = subprocess.run(sealed([sys.executable, "-c", code, folder]), capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual((Path(folder, "made").read_text(), Path(folder, "made").stat().st_uid), ("mine", os.getuid()))

    def test_a_socket_file_is_closed_on_macos_but_not_on_linux(self):
        """A known limit, written down in docs/learn/14-replay.md. If this fails on Linux, the limit is gone: say so there."""
        import socket

        from pullpin.runner import sealed
        with tempfile.TemporaryDirectory(prefix="pullpin-") as folder, socket.socket(socket.AF_UNIX) as listener:
            listener.bind(f"{folder}/s")
            listener.listen()
            command = [sys.executable, "-c", f"import socket; socket.socket(socket.AF_UNIX).connect('{folder}/s')"]
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0, "it works when open")
            reached = subprocess.run(sealed(command), capture_output=True).returncode == 0
            self.assertEqual(reached, sys.platform != "darwin")
