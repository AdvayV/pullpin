# Redis: a missing password is no password

Tested on 25 December 2026 with Redis 8.12.2 on macOS, using a throwaway server.

| How Redis gets its password | When it goes missing |
|---|---|
| **`--requirepass "$REDIS_PASSWORD"`, the usual line in a start script** | **Fails open: any program on the same machine can read the sessions** |
| A file with users (`--aclfile`) | Breaks: the server refuses to start |

**What happens.** If the variable isn't set, the line becomes `--requirepass ""`, and an
empty password means "no password". The shop's own program still sends its password.
`redis-cli` prints that there is nothing to log in to, and then does the work anyway. So
the shop keeps running, and nothing looks broken.

**Is it a security hole?** No, and Redis does warn. Its log says it "does not require
authentication" and accepts "any local client". In its default *protected mode* that
means programs on the same machine only. Protected mode can be switched off, and we
didn't test that. (Docker's official Redis image switches it off, says its documentation.) The risk is that a start script turns a forgotten setting into an open
door for every program on that machine, and the only sign is one line in a log.

**How to avoid it.** Make the script stop when the variable is missing. In a shell,
`"${REDIS_PASSWORD:?not set}"` does that. Or use a users file.

**The same pattern again.** Apache: a missing *list* locks everyone out, a missing *rule*
lets everyone in. Redis: a missing *file* stops it, a missing *value* turns protection off.
Look for places where "nothing" is a valid setting.

**Try it.** In `drills/redis/cache.py`, make `serve` stop when the variable is missing, and
run the drill again.
