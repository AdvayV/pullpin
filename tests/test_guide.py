"""The guide for testing your own system must be true: its example, its fields and its links."""

import re
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.report import as_text
from pullpin.runner import Task

ROOT = Path(__file__).parent.parent
GUIDE = (ROOT / "docs" / "WRITE_A_DRILL.md").read_text()


class GuideTest(unittest.TestCase):
    def test_the_example_prints_what_the_guide_shows(self):
        drill = load_drill(ROOT / "demo" / "starter" / "drill.toml")
        shown = GUIDE.partition("```text\n")[2].partition("```")[0].strip()
        self.assertIn(shown, as_text(drill.name, run_drill(drill)))

    def test_lists_everything_that_can_be_removed(self):
        code = (ROOT / "src" / "pullpin" / "removals.py").read_text()
        known = set(re.findall(r'spec\["kind"\] == "([a-z-]+)"', code))
        listed = set(re.findall(r"^\| `([a-z-]+)` \|", GUIDE.partition("## What can go missing")[2], re.M)) - {"kind"}  # the heading
        self.assertTrue(known)
        self.assertEqual(listed, known)

    def test_names_every_command_a_task_can_have(self):
        for field in Task.__dataclass_fields__.keys() - {"name", "sealed"}:
            self.assertIn(f"`{field}`", GUIDE)

    def test_links_in_all_documents_lead_somewhere(self):
        for page in [ROOT / "README.md", *(ROOT / "docs").rglob("*.md")]:
            for link in re.findall(r"\]\(([^)#\s]+)", page.read_text()):
                if not link.startswith(("http", "mailto")):
                    with self.subTest(f"{page.name}: {link}"):
                        self.assertTrue((page.parent / link).exists())


if __name__ == "__main__":
    unittest.main()
