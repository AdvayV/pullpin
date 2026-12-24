# Removing a file

**What it does.** Deletes one file, such as a certificate or key, from the test copy
only.

**Why we need it.** Files disappear in real life: a certificate isn't renewed, a backup
misses a folder, someone tidies up. Some programs refuse to start. Others start anyway and only write a warning.

**How it stays safe.** Each run gets its own folder (its *world*), filled by a `prepare`
command. Pullpin refuses any path that starts at `/`, contains `..`, or passes through a
link that leads outside. If the file isn't there, the drill stops, because "removing"
nothing would make everything look like it survived.

**Try it.** Change the path in `drills/postgres/drill.toml` to `data/server.crt` and run
the drill. Guess the verdicts before you look.
