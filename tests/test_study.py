"""The study's cases (docs/STUDY.md). If one changes, the report is out of date."""

import re
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict as V
from programs import apache, at, client, missing, postgres, quantum_safe_server

STUDY = Path(__file__).parent.parent / "drills" / "study"
SSHD = at("/usr/sbin/sshd")
NEEDS = {"uv": missing("uv"), "redis-cli": missing("redis-server"), "psql": postgres(), "pg_dump": postgres(), "apache": apache(), "apache-tls": apache(),
         "sshd": SSHD, "sftp": SSHD, "git": SSHD, "rsync": SSHD or missing("rsync"), "ruby": at("/usr/bin/ruby"), "perl": at("/usr/bin/perl"),
         "node": client("node"), "sqlite3": missing("sqlite3"), "s_client": missing("openssl")}
QUANTUM_SAFE = ("05-uv", "07-pip")
EXPECTED = {
    "01b-psql": [V.FAILS_OPEN], "02-pg_dump": [V.FAILS_OPEN], "03-pg_dump": [V.BREAKS], "03b-pg_dump": [V.FAILS_OPEN],
    "04-uv": [V.BREAKS], "05-uv": [V.UNPROVEN], "06-pip": [V.BREAKS], "07-pip": [V.FAILS_OPEN], "08-ruby": [V.UNKNOWN],
    "09-perl": [V.BREAKS], "10-redis-cli": [V.BREAKS], "11-s_client": [V.UNKNOWN], "12-sftp": [V.FAILS_OPEN],
    "13-git": [V.SURVIVES], "14-rsync": [V.SURVIVES], "15-sshd": [V.BREAKS], "16-apache": [V.BREAKS], "17-apache-tls": [V.BREAKS],
    "18-sqlite3": [V.BREAKS, V.FAILS_SILENTLY], "19-node": [V.FAILS_OPEN], "20-python": [V.BREAKS],
}
# The study was made on macOS, and its table stays as it is. Apple's Ruby ignores SSL_CERT_FILE, so there it never worked. Ubuntu's follows it.
HERE = EXPECTED | ({} if sys.platform == "darwin" else {"08-ruby": [V.BREAKS]})
# "Unknown" needs its own reason, or any accident would do.
REASONS = {"08-ruby": "verif", "11-s_client": "accepted a server with an untrusted certificate"}


def why_not(name):
    return NEEDS.get(name.partition("-")[2]) or (quantum_safe_server() if name in QUANTUM_SAFE else None)


class StudyTest(unittest.TestCase):
    def test_every_case_file_has_an_expected_verdict(self):
        self.assertEqual({path.stem for path in STUDY.glob("*.toml")}, EXPECTED.keys())

    def test_the_published_table_says_the_same(self):
        table = re.findall(r"^\| (\d+[ab]?) \| [^|]+ \| `([A-Z ]+)` \|", (STUDY.parents[1] / "docs" / "STUDY.md").read_text(), re.M)
        published = {number: verdict for number, verdict in table if number != "1"}  # case 1 could not be built
        expected = {}
        for name, verdicts in EXPECTED.items():
            number = name.partition("-")[0].lstrip("0")
            expected |= {number + letter: v.value for letter, v in zip("ab" if len(verdicts) > 1 else [""], verdicts)}
        self.assertEqual(published, expected)

    def test_sqlite_told_not_to_make_a_new_database_says_so(self):
        [row] = run_drill(load_drill(STUDY.parent / "sqlite" / "drill.toml"))
        self.assertEqual(row.finding.verdict, V.BREAKS, row.finding.reason)

    def test_verdicts(self):
        cases = [name for name in EXPECTED if not why_not(name)]
        with ThreadPoolExecutor(4) as pool:
            found = dict(zip(cases, pool.map(lambda name: run_drill(load_drill(STUDY / f"{name}.toml"), jobs=2), cases)))
        for name in EXPECTED:
            with self.subTest(name):
                if name not in found:
                    self.skipTest(why_not(name))
                rows = sorted(found[name], key=lambda row: row.task)
                self.assertEqual([row.finding.verdict for row in rows], HERE[name], [row.finding.reason for row in rows])
                for row in rows if name in REASONS else ():
                    self.assertIn(REASONS[name], row.finding.reason)
                self.assertTrue(all(row.finding.hits == row.finding.runs for row in rows), "the rounds disagreed")
