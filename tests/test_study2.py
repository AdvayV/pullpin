"""The second study's 32 cases (docs/STUDY2.md). If one changes, the report is out of date."""

import re
import shutil
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

ROOT = Path(__file__).parent.parent
DOCUMENT = (ROOT / "docs" / "STUDY2.md").read_text()
SORTED = dict(re.findall(r"^\| (\d+[ab]?) \| .* \| (optional|demanded) \| [^|]+ \|$", DOCUMENT.partition("## Results")[0], re.M))
PUBLISHED = {number: verdict for number, verdict in re.findall(r"^\| (\d+[ab]?) \| [^|]+ \| (?:optional|demanded) \| `([A-Z ]+)` \|", DOCUMENT, re.M)}
CASES = {path.stem.partition("-")[0].lstrip("0"): path for path in (ROOT / "drills" / "study2").glob("*.toml")}
NEEDS = {"uv": "uv", "cargo": "cargo", "go": "go", "node": "node", "npm": "npm", "apache": "httpd", "redis": "redis-server", "wget": "wget"}


def can_run(path):
    program = path.stem.partition("-")[2]
    if program == "postgres":
        return any(Path(p).exists() for p in ("/opt/homebrew/opt/postgresql@18/bin", "/usr/local/opt/postgresql@18/bin", "/usr/lib/postgresql/18/bin"))
    if program == "java":
        return any(Path(p).exists() for p in ("/opt/homebrew/opt/openjdk/bin", "/usr/local/opt/openjdk/bin"))
    return shutil.which(NEEDS.get(program, "git")) is not None


class SecondStudyTest(unittest.TestCase):
    def test_every_planned_case_was_run_and_published(self):
        self.assertEqual(len(SORTED), 32)
        self.assertEqual(SORTED.keys(), CASES.keys() - {"4c"})
        self.assertEqual(SORTED.keys(), PUBLISHED.keys())

    def test_the_totals_in_the_text(self):
        totals = Counter((SORTED[number], verdict) for number, verdict in PUBLISHED.items())
        self.assertEqual(totals, {("optional", "FAILS OPEN"): 13, ("optional", "BREAKS"): 1, ("demanded", "FAILS OPEN"): 6, ("demanded", "BREAKS"): 12})
        insists = {"1b", "2b", "3b", "4b", "7b", "8b"}  # an option or a command, not the name of a file
        named = Counter(verdict for number, verdict in PUBLISHED.items() if SORTED[number] == "demanded" and number not in insists)
        self.assertEqual(named, {"FAILS OPEN": 6, "BREAKS": 6})
        for text, said in (("STUDY2.md", "right in 25 of 32 cases"), ("REPORT.md", "In 6 of 12 cases"), ("PITCH.md", "In six of twelve cases")):
            self.assertIn(said, " ".join((ROOT / "docs" / text).read_text().split()))

    def check(self, group):
        chosen = [number for number in sorted(CASES) if int(re.match(r"\d+", number).group()) in group]
        numbers = [number for number in chosen if can_run(CASES[number])]
        with ThreadPoolExecutor(3) as pool:
            found = dict(zip(numbers, pool.map(lambda number: run_drill(load_drill(CASES[number]), jobs=2), numbers)))
        for number in chosen:
            with self.subTest(CASES[number].stem):
                if number not in found:
                    self.skipTest("this program isn't installed")
                [row] = found[number]
                expected = Verdict.FAILS_OPEN if number == "4c" else Verdict(PUBLISHED[number])  # an extra case, not counted
                self.assertEqual(row.finding.verdict, expected, row.finding.reason)
                self.assertEqual(row.finding.hits, row.finding.runs, "the rounds disagreed")

    def test_package_managers(self):
        self.check({1, 2, 3, 4, 16})

    def test_servers(self):
        self.check({5, 6, 7, 11, 12})

    def test_programs_without_a_server(self):
        self.check({8, 9, 10, 13})

    def test_clients(self):
        self.check({14, 15, 17, 18})


if __name__ == "__main__":
    unittest.main()
