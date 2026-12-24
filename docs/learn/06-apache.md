# Apache: missing lists lock the door, missing rules open it

Tested on 25 December 2026 with Apache 2.4.67 (part of macOS), running from a temporary
folder. Four pages are protected in four common ways. Then one file is taken away.

| What went missing | What happened to the page it protects |
|---|---|
| The list of passwords | Breaks: nobody gets in, not even members |
| The list of group members | Breaks: nobody gets in |
| **The `.htaccess` file with the rules** | **Fails open: strangers can read the page** |
| **An optional file with the rules** (`IncludeOptional`) | **Fails open: strangers can read the page** |

**The pattern.** If Apache knows a page is protected but can't find the list, it refuses
everyone. If the *rule itself* disappears, Apache doesn't know the page was ever
protected. We read its log for the missing `IncludeOptional` file: it started normally
and gave no warning.

**Is it a security hole?** No. "Optional" means exactly that, and an absent `.htaccess`
is normal for most folders. It is a trap for people: a forgotten file in a backup or a
new server quietly makes private pages public.

**How to avoid it.** Put the rule in the main settings, or use `Include` with the exact
file name, which makes Apache refuse to start when the file is missing.

**Try it.** In `drills/apache/site.py`, change `IncludeOptional {world}/rules/*.conf` to
`Include {world}/rules/protect.conf` and run the drill again.
