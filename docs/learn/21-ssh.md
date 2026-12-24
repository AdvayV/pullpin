# SSH and the list of known servers

Tested on 25 December 2026 with OpenSSH 10.5p1 on macOS, using private servers.

SSH writes down the key of every server it meets, in a file called `known_hosts`. Next
time, a different key means someone may be pretending to be that server.

| A script's setting | When the list goes missing |
|---|---|
| Default | Breaks: "Host key verification failed" |
| **`StrictHostKeyChecking=accept-new`** | **Fails open: it logs in to an impostor** |

**What happens.** `accept-new` means "trust servers you have never met, refuse ones whose
key changed". Without the list, SSH has never met anyone, so every server is new. New
machines and containers start exactly like that. SSH does print one line, "Permanently
added ... to the list of known hosts", which looks the same as on any first visit.

**Is it a security hole?** No, it does what it says, and it is safer than the old habit of
switching the check off. But it protects only a machine that remembers.

**How to avoid it.** Ship the list of known servers with the machine or container, and
keep the default setting for scripts.

**How we tested the impostor.** Two servers run, both claiming to be "shop", with
different keys. The guard asks: if the impostor had answered first, would this script have
logged in? In the untouched copy the answer is no for both settings.

**Try it.** `PYTHONPATH=src python3 -m pullpin run drills/ssh/drill.toml`
