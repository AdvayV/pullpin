"""The study's cases (docs/STUDY.md). If one changes, the report is out of date."""

import re
import shutil
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict as V

STUDY = Path(__file__).parent.parent / "drills" / "study"
POSTGRES = any(Path(p).exists() for p in ("/opt/homebrew/opt/postgresql@18/bin", "/usr/local/opt/postgresql@18/bin", "/usr/lib/postgresql/18/bin"))
NEEDS = {"uv": shutil.which("uv"), "redis-cli": shutil.which("redis-server"), "psql": POSTGRES, "pg_dump": POSTGRES,
         "apache": shutil.which("httpd"), "apache-tls": shutil.which("httpd"), "sshd": Path("/usr/sbin/sshd").exists()}
EXPECTED = {
    "01b-psql": [V.FAILS_OPEN], "02-pg_dump": [V.FAILS_OPEN], "03-pg_dump": [V.BREAKS], "03b-pg_dump": [V.FAILS_OPEN],
    "04-uv": [V.BREAKS], "05-uv": [V.UNPROVEN], "06-pip": [V.BREAKS], "07-pip": [V.FAILS_OPEN], "08-ruby": [V.UNKNOWN],
    "09-perl": [V.BREAKS], "10-redis-cli": [V.BREAKS], "11-s_client": [V.UNKNOWN], "12-sftp": [V.FAILS_OPEN],
    "13-git": [V.SURVIVES], "14-rsync": [V.SURVIVES], "15-sshd": [V.BREAKS], "16-apache": [V.BREAKS], "17-apache-tls": [V.BREAKS],
    "18-sqlite3": [V.BREAKS, V.FAILS_SILENTLY], "19-node": [V.FAILS_OPEN], "20-python": [V.BREAKS],
}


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
        cases = [name for name in EXPECTED if NEEDS.get(name.partition("-")[2], True)]
        with ThreadPoolExecutor(4) as pool:
            found = dict(zip(cases, pool.map(lambda name: run_drill(load_drill(STUDY / f"{name}.toml"), jobs=2), cases)))
        for name in EXPECTED:
            with self.subTest(name):
                if name not in found:
                    self.skipTest("this program isn't installed")
                rows = sorted(found[name], key=lambda row: row.task)
                self.assertEqual([row.finding.verdict for row in rows], EXPECTED[name], [row.finding.reason for row in rows])
                self.assertTrue(all(row.finding.hits == row.finding.runs for row in rows), "the rounds disagreed")
