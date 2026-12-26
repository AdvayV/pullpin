# The gateway

**What it is.** A guard house between AI agents and everything they use. It is a
Cloudflare Worker: a small program that Cloudflare can run in front of a website. Here it
runs in Cloudflare's own simulator on your computer, with no account.

```mermaid
flowchart LR
    agent["Agent<br/>holds a stand-in key"] --> gate
    subgraph gate["Gateway"]
        who["Who is this?"] --> may["Allowed?<br/>Approved?"] --> write["Write it down"] --> swap["Swap in the real key"]
    end
    swap --> server["Tool server or web API"]
    person["A person"] -- "approves one exact action" --> gate
```

**Five ideas worth understanding**

1. *Stand-in keys.* The agent never holds the real key. If its key leaks, it only works
   here, only for its own servers, and can be cancelled in one place. The gateway stores
   just a fingerprint (SHA-256) of each stand-in.
2. *No record, no key.* An action is written down before the real key is used. If the
   record can't be written, the action doesn't happen. That is safer than logging
   afterwards, where a crash leaves an action nobody can see.
3. *Approval of one exact action.* "Refund order 1002, 30" gets a fingerprint of its own.
   Approving it doesn't approve 900, or another order, or a second time. If the gateway rechecks
   what the action is based on, the person sees that too, and approves both together.
4. *Refuse, never hide.* When a tool is taken away, the gateway says "permission denied".
   [Our experiments](11-hidden-or-refused.md) showed why.
5. *Pass on your own reading.* The server receives the message as the gateway understood
   it, never the original text, so the two can't disagree about what was asked. A number that would
   be rounded on the way is refused: send it as text. So is an input named twice, as `amount` and `Amount`. The
   gateway also says itself how the text is to be read. It used to pass on what the agent said about that, and
   [an approval for 10 could become 900](29-the-sixth-reviewer.md).

**Ways in that are closed, each with a test:** following a redirect with the real key, a
server that repeats the key back, paths in disguise such as `%2e%2e%2F`, batches of
messages, and agents approving themselves.

**How we know it doesn't change behaviour.** The support desk runs twice, with and without
the gateway, and the verdicts must be identical.

**What a person sees.** `/pending` lists what waits, and says for each action whether it needs a yes
(`"waitsFor": "approval"`) or happens unless someone stops it (`"delay"`, with the time). `/records/AGENT` gives one
page at a time, and its last item says where to read on.

**What it doesn't do yet.** Prices and budgets count tool calls, not web requests. Only actions are recorded: tool calls and web requests. Asking for the
list of tools isn't. It keeps the real key out of answers that repeat it by accident, but a server
that wants to give its key away always can. It has run in Cloudflare's simulator
only, on a Mac and on Linux, never on Cloudflare's network ([the test for that is ready](28-ready-for-the-real-network.md)). It can't stop an agent that has another way to reach
the server, so the real server should accept the gateway's key only.

**Try it.** `python3 -m pullpin run demo/desk/gateway.toml` (first `npm install` in
`edge/`). Then read `edge/test/gateway.test.ts`: each test is one promise.
