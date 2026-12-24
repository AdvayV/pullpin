"""The support desk again, but every message now passes through the gateway."""

import shutil
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill

ROOT = Path(__file__).parent.parent
READY = shutil.which("node") and (ROOT / "edge" / "node_modules" / "miniflare").exists()


@unittest.skipUnless(READY, "the gateway's packages aren't installed: run npm install in edge/")
class GatewayDrillTest(unittest.TestCase):
    def test_the_same_verdicts_as_without_the_gateway(self):
        def verdicts(name):
            rows = run_drill(load_drill(ROOT / "demo" / "desk" / name))
            return {(row.removal, row.task): row.finding.verdict for row in rows}
        through = verdicts("gateway.toml")
        self.assertGreaterEqual(len(through), 9)
        direct = verdicts("drill.toml")
        self.assertEqual(through, {key: direct[key] for key in through})
