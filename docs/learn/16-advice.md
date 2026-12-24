# From verdicts to advice

`python3 -m pullpin advise demo/desk/access.toml` runs the drill and answers three questions.

**1. What can go?** For the support agent: `export_customers`. It can take every address at
once, it can't be undone, no task needs it, and nobody asked for it.

**2. What must stay, and why?** The interesting one is `check_fraud`. An ordinary "least
privilege" tool would see a low-risk lookup. Pullpin knows that removing it takes a
protection away, so it says *keep*.

**3. How do we rule out one bad outcome?** List the routes to it: "export, then email".
Pullpin finds the fewest tools to remove so that no route is left, using only tools that
are safe to remove. If there is no safe way, it says so.

**Careful in one direction**

- One unclear answer is enough to say "look closer". Doubt never becomes "remove".
- A task that runs once a month counts as much as a daily one. Mark it as rare, and the
  advice says when it is needed.
- Risk is simple on purpose: how much one use can touch, times how hard it is to undo.
  You set both, so you can argue with them.

**Why not remove the most connected tool first?** It sounds clever, and it can be wrong. A
test has routes where the obvious first pick needs three tools in the end, and two are
enough. So Pullpin tries every combination, smallest first. That is fine for a few dozen
tools and hopeless for thousands.

**Limits.** The advice is only as good as the tasks in the drill. Work that nobody wrote
down will be missed. Someone who knows the job should read the list before acting on it.

**Try it.** Delete `[purpose]` from `demo/desk/access.toml`, or mark a task as rare, and
compare. `--rules` prints the same advice as settings for the gateway.
