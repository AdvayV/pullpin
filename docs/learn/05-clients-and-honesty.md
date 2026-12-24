# Five everyday clients, and an honest "can't tell"

Tested on 25 December 2026 on macOS. Each program downloads a page over HTTPS from a
server on the same computer, then something is taken away from the program only.

| Program | RSA switched off | List of trusted certificates missing |
|---|---|---|
| wget 1.25.0 | Breaks | Breaks |
| Python 3.15.3 | Breaks | Breaks |
| curl 8.7.1 (Apple's) | **Unproven** | Breaks |
| git 2.98.0 | **Unproven** | Breaks |
| Node 22.24.0 | **Unproven** | Breaks |

**What "unproven" means.** curl, git and Node kept working, but that says nothing about
RSA. They don't read the OpenSSL setting Pullpin changes: curl and git use Apple's own
library here, and Node carries its own copy of OpenSSL. RSA was never really gone for
them. A tool that reported "survives" would be telling a comfortable lie.

**The good news.** With the trusted certificates gone, all five refuse to connect. Each
drill also offers the program an impostor server, and none of them accepts it.

**Try it.** In `drills/https-clients/lab.py`, make the Python client skip certificate
checks and run its drill. Read what the verdict becomes, and why.
