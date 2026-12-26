import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest import mock

from pullpin.proof import CannotTell, check_chain, check_receipt, compare, stale_rules


def chain(*entries):
    """Records exactly as the gateway makes them."""
    made, previous = [], ""
    for number, (kind, data) in enumerate(entries, 1):
        text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
        entry = {"number": number, "time": 1000 + number, "kind": kind, "text": text, "data": data, "previous": previous}
        previous = sha256(f"{number}\n{1000 + number}\n{kind}\n{previous}\n{text}".encode()).hexdigest()
        made.append(entry | {"hash": previous})
    return made


def refund(order, amount, outcome="done"):
    ask = {"server": "desk", "tool": "refund", "arguments": {"order": order, "amount": amount}}
    return [("asked", ask), ("answered", ask | {"outcome": outcome, "said": "naïve ☃"})]


RECORDS = chain(*refund("1", 30), *refund("2", 50))


class ChainTest(unittest.TestCase):
    def test_an_untouched_chain_is_fine(self):
        self.assertEqual(check_chain(RECORDS), [])

    def test_every_kind_of_edit_is_noticed(self):
        def changed(edit):
            records = copy.deepcopy(RECORDS)
            edit(records)
            return check_chain(records)
        self.assertTrue(changed(lambda r: r[0]["data"]["arguments"].update(amount=3)))
        self.assertTrue(changed(lambda r: r.pop(1)))
        self.assertTrue(changed(lambda r: r.insert(1, r[2])))
        self.assertTrue(changed(lambda r: r[2].update(time=5)))
        self.assertTrue(changed(lambda r: r.pop(0)))


class ReceiptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        for command in (["genpkey", "-algorithm", "ed25519", "-out", "key.pem"], ["pkey", "-in", "key.pem", "-pubout", "-out", "public.pem"]):
            subprocess.run(["openssl", *command], cwd=cls.folder, check=True, capture_output=True)

    def receipt(self, records):
        text = json.dumps({"agent": "support", "count": len(records), "last": records[-1]["hash"] if records else "", "time": 9})
        (self.folder / "text").write_text(text)
        subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", "key.pem", "-rawin", "-in", "text", "-out", "signature"],
                       cwd=self.folder, check=True, capture_output=True)
        return {"text": text, "signature": (self.folder / "signature").read_bytes().hex()}

    def check(self, records, receipt):
        return check_receipt(records, receipt, self.folder / "public.pem")

    def test_a_receipt_still_fits_after_more_was_added(self):
        self.assertEqual(self.check(RECORDS, self.receipt(RECORDS[:2])), [])

    def test_a_receipt_from_before_the_first_record(self):
        empty = self.receipt([])
        self.assertEqual(self.check([], empty), [])
        self.assertEqual(self.check(RECORDS, empty), [])

    def test_shortening_the_records_or_rewriting_the_past_is_noticed(self):
        receipt = self.receipt(RECORDS)
        self.assertTrue(self.check(RECORDS[:2], receipt), "the end was cut off, though the chain itself is fine")
        rewritten = chain(*refund("1", 3), *refund("2", 50))  # a perfect new chain with a different past
        self.assertEqual(check_chain(rewritten), [])
        self.assertTrue(self.check(rewritten, receipt))

    def test_an_openssl_that_cannot_check_is_not_called_a_forgery(self):
        """macOS comes with LibreSSL, which doesn't know this kind of signature."""
        receipt = self.receipt(RECORDS)
        with self.assertRaisesRegex(CannotTell, "key"):
            check_receipt(RECORDS, receipt, self.folder / "no-such-key.pem")
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "openssl").write_text('#!/bin/sh\n[ "$1" = version ] && echo "LibreSSL 3.3.6" && exit\necho "unknown option" >&2; exit 1\n')
            (Path(folder) / "openssl").chmod(0o755)
            for place in [folder, *(["/usr/bin"] if sys.platform == "darwin" else [])]:  # a pretend one everywhere, and the real one where it exists
                with self.subTest(place), mock.patch.dict(os.environ, {"PATH": place}), self.assertRaisesRegex(CannotTell, "OpenSSL 3.*LibreSSL"):
                    self.check(RECORDS, receipt)

    def test_a_forged_receipt_is_noticed(self):
        receipt = self.receipt(RECORDS)
        self.assertTrue(self.check(RECORDS, receipt | {"text": receipt["text"].replace('"count": 4', '"count": 2')}))
        self.assertTrue(self.check(RECORDS, receipt | {"signature": "00" * 64}))


class CompareTest(unittest.TestCase):
    MATCH = {"refund": {"what": "refund", "inputs": ["order", "amount"]}}

    def differences(self, ledger):
        return compare(RECORDS, ledger, self.MATCH)

    def test_agreement(self):
        self.assertEqual(self.differences([{"what": "refund", "order": "2", "amount": 50}, {"what": "refund", "order": "1", "amount": 30},
                                           {"what": "email", "to": "x"}]), [])

    def test_missing_invented_changed_and_doubled(self):
        one, two = {"what": "refund", "order": "1", "amount": 30}, {"what": "refund", "order": "2", "amount": 50}
        self.assertIn("never happened", self.differences([one])[0])
        self.assertIn("nobody recorded", self.differences([one, two, {"what": "refund", "order": "9", "amount": 900}])[0])
        self.assertEqual(len(self.differences([one, {**two, "amount": 500}])), 2)
        self.assertIn("nobody recorded", self.differences([one, two, two])[0])

    def test_answers_may_come_back_in_another_order(self):
        (ask1, no), (ask2, yes) = refund("1", 30, "failed"), refund("2", 50)
        self.assertEqual(compare(chain(ask1, ask2, yes, no), [{"what": "refund", "order": "2", "amount": 50}], self.MATCH), [])

    def test_an_action_without_an_answer_is_pointed_out(self):
        self.assertIn("answer was never recorded", compare(chain(refund("1", 30)[0]), [], self.MATCH)[0])

    def test_a_failed_action_is_not_expected_in_the_system(self):
        self.assertEqual(compare(chain(*refund("1", 30, "failed")), [], self.MATCH), [])


class StaleRulesTest(unittest.TestCase):
    TOOLS = [{"name": "refund", "inputSchema": {"properties": {"amount": {}}}}, {"name": "email", "inputSchema": {"properties": {}}}]

    def test_finds_rules_that_do_nothing(self):
        rules = [{"tool": "refund", "how": "refused"}, {"tool": "refund", "how": "limited", "input": "amount", "most": 5},
                 {"tool": "old_tool", "how": "refused"}, {"tool": "email", "how": "limited", "input": "size", "most": 1}]
        found = stale_rules(rules, self.TOOLS)
        self.assertEqual([rule for rule, _ in found], rules[1:])
        for (_, why), word in zip(found, ("already refused", "no longer exists", "no input")):
            self.assertIn(word, why)

    def test_a_rule_that_never_fired_is_not_called_useless(self):
        """A lock nobody has tried is still a lock."""
        self.assertEqual(stale_rules([{"tool": "refund", "how": "refused"}], self.TOOLS), [])
