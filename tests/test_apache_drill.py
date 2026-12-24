"""Which of Apache's ways to protect a page fail safely when a file goes missing?"""

import subprocess
import sys
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

FOLDER = Path(__file__).parent.parent / "drills" / "apache"
INSTALLED = subprocess.run([sys.executable, FOLDER / "site.py", "installed"]).returncode == 0


@unittest.skipUnless(INSTALLED, "Apache httpd isn't installed")
class ApacheDrillTest(unittest.TestCase):
    def test_missing_lists_lock_everyone_out_but_missing_rules_let_everyone_in(self):
        found = {(row.removal, row.task): row.finding for row in run_drill(load_drill(FOLDER / "drill.toml"))}
        changed = {key: f.verdict for key, f in found.items() if f.verdict is not Verdict.SURVIVES}
        self.assertEqual(changed, {
            ("the password file", "password file set by the main settings"): Verdict.BREAKS,
            ("the password file", "rules in an .htaccess file"): Verdict.BREAKS,
            ("the password file", "group file"): Verdict.BREAKS,
            ("the password file", "rules in an optional include"): Verdict.BREAKS,
            ("the group file", "group file"): Verdict.BREAKS,
            ("the .htaccess file", "rules in an .htaccess file"): Verdict.FAILS_OPEN,
            ("the included rules file", "rules in an optional include"): Verdict.FAILS_OPEN,
        })
        self.assertEqual(len(found), 16)
