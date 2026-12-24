"""What SSH does when its list of known servers is missing."""

import shutil
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

DRILL = Path(__file__).parent.parent / "drills" / "ssh" / "drill.toml"


@unittest.skipUnless(shutil.which("ssh") and Path("/usr/sbin/sshd").exists(), "OpenSSH isn't installed")
class SshDrillTest(unittest.TestCase):
    def test_verdicts(self):
        found = {row.task: row.finding for row in run_drill(load_drill(DRILL))}
        self.assertEqual({task: f.verdict for task, f in found.items()}, {
            "a script with default settings": Verdict.BREAKS,
            "a script that accepts new servers": Verdict.FAILS_OPEN,
        }, {task: f.reason for task, f in found.items()})
