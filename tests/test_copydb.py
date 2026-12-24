import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

import pullpin

COPY = [sys.executable, str(Path(pullpin.__file__).parent / "copydb.py")]


class CopyTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.original, self.copy = Path(folder.name) / "shop.db", Path(folder.name) / "copy.db"
        with self.open(self.original) as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("CREATE TABLE accounts (name TEXT, money INTEGER)")
            db.executemany("INSERT INTO accounts VALUES (?, ?)", [("a", 500), ("b", 500)])

    def open(self, path):
        db = sqlite3.connect(path, timeout=10)
        self.addCleanup(db.close)
        return db

    def make_copy(self):
        return subprocess.run([*COPY, self.original, self.copy], capture_output=True, text=True)

    def rows(self, path):
        return self.open(path).execute("SELECT name, money FROM accounts ORDER BY name").fetchall()

    def test_neither_side_sees_the_others_changes(self):
        self.assertEqual(self.make_copy().returncode, 0)
        with self.open(self.copy) as db:
            db.execute("UPDATE accounts SET money = 0")
        with self.open(self.original) as db:
            db.execute("INSERT INTO accounts VALUES ('c', 1)")
        self.assertEqual(self.rows(self.original), [("a", 500), ("b", 500), ("c", 1)])
        self.assertEqual(self.rows(self.copy), [("a", 0), ("b", 0)])

    def test_a_copy_taken_while_others_write_is_never_half_done(self):
        """Money moves between two accounts all the time; the total must be right in every copy."""
        stop = threading.Event()

        def move():
            db = sqlite3.connect(self.original, timeout=10)
            while not stop.is_set():
                with db:
                    db.execute("UPDATE accounts SET money = money - 1 WHERE name = 'a'")
                    db.execute("UPDATE accounts SET money = money + 1 WHERE name = 'b'")
            db.close()

        mover = threading.Thread(target=move)
        mover.start()
        try:
            for _ in range(10):
                self.assertEqual(self.make_copy().returncode, 0)
                self.assertEqual(sum(money for _, money in self.rows(self.copy)), 1000)
                self.copy.unlink()
        finally:
            stop.set()
            mover.join()

    def test_never_writes_over_something_that_exists(self):
        self.copy.write_text("precious")
        result = self.make_copy()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.copy.read_text(), "precious")

    def test_a_missing_original_is_an_error_not_an_empty_copy(self):
        self.original.unlink()
        self.assertNotEqual(self.make_copy().returncode, 0)
        self.assertFalse(self.copy.exists() or self.original.exists())
