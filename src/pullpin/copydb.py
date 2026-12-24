"""Copy a SQLite database as it is at one moment, even while others are writing to it.

  copydb.py ORIGINAL COPY

Copying the file itself could catch a change half done. SQLite's own backup can't. The
original is opened for reading only. This file runs on its own.
"""

import sqlite3
import sys
from pathlib import Path


def copy(original: Path, destination: Path) -> None:
    if destination.exists():
        sys.exit(f"{destination} already exists, so nothing was copied")
    source = sqlite3.connect(f"{original.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
    target = sqlite3.connect(destination)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


if __name__ == "__main__":
    try:
        copy(Path(sys.argv[1]), Path(sys.argv[2]))
    except sqlite3.Error as problem:
        sys.exit(f"can't copy {sys.argv[1]}: {problem}")
