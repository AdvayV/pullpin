# Testing on recorded traffic

**The idea.** Record how an agent uses its tools once. After that, test it as often as you
like against the recording, and nothing real is touched. No money moves and no email is
sent.

**What the stand-in does**

- A question that was recorded gets the recorded answer.
- A *write*, such as a refund, is caught and written down, never carried out.
- Anything else is something nobody knows. It doesn't invent an answer; it notes a doubt.

**Facts and guesses.** Take the fraud check away and the agent tries to refund 900 to a
fraudster. That refund was never recorded, because the healthy agent never made it. What
the real system would have answered is a guess. But that the agent *tried* is a fact. So:

- what happened before the first guess, and the attempt itself, counts;
- everything after it doesn't, and the verdict becomes `UNKNOWN`, never `SURVIVES`.

**The seal.** Being careful isn't enough: a program could still open a connection of its
own. A sealed task runs without any network, enforced by the operating system
(`sandbox-exec` on macOS, `unshare` on Linux). The tests try four ways out: a connection to an address, one to a
name, a loose packet and a child program. All four work when open and fail when sealed. If a computer forbids the
seal, the drill stops and says so.

**Limits.** A real AI agent needs the network to reach its model, so it can't be sealed
this way. On Linux the seal has a gap: programs on the same computer can also talk through a *socket
file*, as databases often do. macOS blocks that, `unshare` doesn't, and a test keeps this sentence true. A
sealed program on Linux also sees itself as the user "nobody", though it can still use your files. And a recording
only knows the questions that were asked.

**Try it.** `python3 -m pullpin run demo/desk/replay.toml`. Then open `demo/desk/agent.py`,
make it greet the customer differently, and see how quickly a recording becomes unsure.
