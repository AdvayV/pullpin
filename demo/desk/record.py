"""Record how the healthy agent handles both customers, using the real tools once."""

import os
import subprocess
import sys
from pathlib import Path

relay = Path(sys.argv[1]) / "relay.py"
for order in ("1001", "1002"):
    recording = Path(os.environ["PULLPIN_SHARED"]) / order
    recording.mkdir()
    subprocess.run([sys.executable, "agent.py", order, sys.executable, relay, "desk", "--", sys.executable, "tools.py"],
                   env=os.environ | {"PULLPIN_WORLD": str(recording)}, check=True)
