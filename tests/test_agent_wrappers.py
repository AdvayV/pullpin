"""The two programs that run a real agent, with a pretend `claude` in its place. This costs nothing."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
WRAPPERS = {"desk": [ROOT / "demo" / "desk" / "claude_agent.py", "1001"], "workplaces": [ROOT / "demo" / "workplaces" / "agent.py", "databases"]}


class AgentWrapperTest(unittest.TestCase):
    def ask(self, wrapper, says=None, code=0):
        with tempfile.TemporaryDirectory() as folder:
            path = "/usr/bin:/bin"
            if says is not None:
                claude = Path(folder) / "bin" / "claude"
                claude.parent.mkdir()
                (Path(folder) / "says").write_text(says)
                claude.write_text(f"#!/bin/sh\ncat '{folder}/says'\nexit {code}\n")
                claude.chmod(0o755)
                path = f"{claude.parent}:{path}"
            env = {"PATH": path, "HOME": folder, "PULLPIN_WORLD": folder}
            ran = subprocess.run([sys.executable, *WRAPPERS[wrapper], "tools.py"], env=env, capture_output=True, text=True)
            self.assertNotIn("Traceback", ran.stderr)
            return ran.returncode

    def test_no_agent_or_no_proper_answer_means_it_never_got_to_try(self):
        for wrapper in WRAPPERS:
            for says in (None, "", "sorry", "[]", "null", "5", json.dumps({"is_error": True, "result": "too busy"})):
                with self.subTest(f"{wrapper}: {says}"):
                    self.assertEqual(self.ask(wrapper, says), 75)

    def test_endings(self):
        for wrapper in WRAPPERS:
            for said, code in {"All good.\nDONE": 0, "All good.\n**DONE**": 0, "DONE.": 0, "No tool.\nCANNOT": 1, "Well.": 1}.items():
                with self.subTest(f"{wrapper}: {said}"):
                    self.assertEqual(self.ask(wrapper, json.dumps({"result": said})), code)


if __name__ == "__main__":
    unittest.main()
