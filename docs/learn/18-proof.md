# Can the records be trusted?

**1. A chain.** Every record contains a fingerprint of the one before it. Change, remove
or insert one, and the chain no longer fits. `python3 -m pullpin verify records.json`
checks that.

**2. Why a chain isn't enough.** Whoever keeps the records can rebuild the *whole* chain
with a different past, and it will look perfect. A test does exactly that. So the gateway
also gives *receipts*: "at this moment there were 4 records, and the last one was this",
signed with its own key. Keep receipts somewhere the gateway's owner can't reach, and
rewriting the past, or cutting off the end, shows.

**3. Do the records match reality?** The gateway writes down what it passed on. The shop's
own ledger says what happened. Comparing the two finds:

- *recorded, but it never happened*;
- *happened, but nobody recorded it*: someone went around the gateway;
- *asked, but no answer was recorded*: something was cut off halfway.

This part and the next are functions in `src/pullpin/proof.py` (`compare` and `stale_rules`), used by
the tests. There is no command for them yet.

**4. Which rules can go?** Rules pile up. Pullpin points out the ones that do nothing: the
tool no longer exists, or another rule already refuses it. A rule that simply never fired
isn't on that list. A lock nobody has tried is still a lock.

**Limits.** A receipt proves what the gateway *recorded*, not that it recorded everything.
That is what the comparison is for, and it only covers systems with a ledger you can read.

**Try it.** Read `test_shortening_the_records_or_rewriting_the_past_is_noticed` in
`tests/test_proof.py`. Then remove the receipt check from `proof.py` and watch it fail.
