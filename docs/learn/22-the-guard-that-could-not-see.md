# The guard that couldn't see

This is about a mistake in Pullpin itself.

**What a guard does.** It checks a protection from outside: "can a stranger read this page?"
Guards run in a clean environment, so that removing something from the program can't break
the guard as well.

**What went wrong.** Some guards ask a different question: "if an impostor had answered,
would the program have trusted it?" To find out, they must run the program again. They did,
in the clean environment, where nothing was missing. So they always answered "still safe".

**How we noticed.** psql without its encryption setting came out as `SURVIVES`. The manual
says it should accept a server without encryption. When a result and a manual disagree, one
of them is wrong, and this time it was us.

**The fix.** Those questions now go under `what_if`, which runs in the program's own
environment. A misspelled field in a drill file is now refused too, because a guard that
never runs also looks like "still safe".

**The lesson.** The most dangerous bug in a safety tool is a false "all clear". It is the
same thing Pullpin looks for in other software: a check that disappears without a word.
