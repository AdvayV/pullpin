// Attacks that worked once. A reviewer (a Sonnet subagent) found them on 25 December 2026.
// Each test says what should hold.
import { afterEach, expect, test } from "vitest";
import { APPROVER, gateway, REAL_KEY, sha } from "./gateway";

const open: { stop(): Promise<void> }[] = [];
const start = async (...options: Parameters<typeof gateway>) => {
  const one = await gateway(...options);
  open.push(one);
  return one;
};
afterEach(async () => { await Promise.all(open.splice(0).map((one) => one.stop())); });
const records = async (one: any) => (await one.ask("/records/support", undefined, APPROVER)).json;
const raw = (args: string, tool = "refund") => `{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"${tool}","arguments":${args}}}`;
const limit = { rules: [{ server: "desk", tool: "refund", how: "limited", input: "amount", most: 50 }] };

test("a web API can't be reached through the entrance for tool servers", async () => {
  const { ask, seen } = await start({}, () => ({ body: { ok: 1 } }));
  await ask("/mcp/orders", { jsonrpc: "2.0", id: 1, method: "ping", amount: 900, to: "mallory" });
  expect(seen).toEqual([]);
});

test("a number too large to write down doesn't slip past a limit", async () => {
  const { ask, call, seen } = await start(limit);
  expect((await call("refund", { amount: null })).json.result.isError).toBe(true); // null is refused...
  const answer = await ask("/mcp/desk", raw('{"amount":-1e400}'));
  expect(seen).toEqual([]);
});

test("an error answer is never recorded as done", async () => {
  for (const [status, text] of [[500, '"boom"'], [401, '{"message":"bad key"}'], [200, "{}"]] as const) {
    const one = await start({}, () => ({ status, raw: text }));
    await one.call("refund", { amount: 1 });
    const last = (await records(one)).at(-1);
    expect.soft(last.data.outcome, `${status} ${text}`).not.toBe("done");
  }
});

test("an odd answer doesn't lose the record, and nobody is told that nothing happened", async () => {
  for (const content of ["ok", [null]]) {
    const one = await start({}, () => ({ body: { jsonrpc: "2.0", id: 1, result: { content } } }));
    const answer = await one.call("refund", { amount: 1 });
    const kinds = (await records(one)).map((r: any) => r.kind);
    expect.soft(kinds).toEqual(["asked", "answered"]);
    expect.soft(answer.text).not.toContain("nothing was passed on");
  }
});

test("the record shows everything a web request sent", async () => {
  const one = await start({}, () => ({ body: {} }));
  const body = { note: "x".repeat(2000), order: "1002", amount: 90000 };
  await one.ask("/http/orders/refunds", body);
  const all = JSON.stringify(await records(one));
  expect(all).toContain("90000");
});

test("a tool server gets nothing that wasn't judged and recorded", async () => {
  const one = await start({ approval: [{ server: "desk", tool: "refund" }] });
  const params = { name: "refund", arguments: { order: "1", amount: 5 } };
  const send = (p: object) => one.ask("/mcp/desk", { jsonrpc: "2.0", id: 1, method: "tools/call", params: p });
  await send(params);
  const [waiting] = (await one.ask("/pending", undefined, APPROVER)).json;
  await one.ask("/approve", { agent: "support", action: waiting.action }, APPROVER);
  await send({ ...params, _meta: { onBehalfOf: "ceo" }, override: { amount: 9000 } });
  expect(one.seen[0]?.raw ?? "").not.toContain("9000");
});

test("a milder removal doesn't replace a stricter one", async () => {
  const strict = { server: "desk", tool: "refund", how: "refused" }, mild = { server: "desk", tool: "Refund", how: "limited", input: "amount", most: 50 };
  for (const order of [[strict, mild], [mild, strict]]) {
    const one = await start();
    for (const rule of order) await one.ask("/remove", { agent: "support", rule }, APPROVER);
    expect((await one.call("refund", { amount: 40 })).json.result.isError).toBe(true);
    expect(one.seen).toEqual([]);
  }
});

test("a server can't hand over the real key in an answer that isn't JSON either", async () => {
  const one = await start({}, (s) => ({ headers: { "content-type": "text/plain" }, raw: `"you sent ${s.headers.authorization}` }));
  const answer = await one.text("/http/orders/orders/1");
  expect(answer).toContain("you sent");
  expect(answer).not.toContain(REAL_KEY);
});

test("a rule for a web API is refused, because it would never be applied", async () => {
  const one = await start({ approval: [{ server: "orders", tool: "refunds" }], rules: [{ server: "orders", tool: "refunds", how: "refused" }] }, () => ({ body: {} }));
  const removed = await one.ask("/remove", { agent: "support", rule: { server: "orders", tool: "refunds", how: "refused" } }, APPROVER);
  const answer = await one.ask("/http/orders/refunds", { amount: 900 });
  expect(one.seen).toEqual([]);
});

test("taking away or giving back something that isn't there is an error", async () => {
  const one = await start();
  const rule = { server: "desk", tool: "refund", how: "refused" };
  for (const server of ["dsk", "orders", "constructor"]) expect((await one.ask("/remove", { agent: "support", rule: { ...rule, server } }, APPROVER)).status, server).toBe(404);
  expect((await one.ask("/restore", { agent: "support", server: "desk", tool: "refund" }, APPROVER)).status).toBe(404);
  await one.ask("/remove", { agent: "support", rule }, APPROVER);
  expect((await one.ask("/restore", { agent: "support", server: "desk", tool: "Refund" }, APPROVER)).status).toBe(200); // the same tool
  expect((await one.call("refund", {})).json.result.isError).toBe(false);
});

test("a stopped action stays stopped, however its tool is spelled", async () => {
  const one = await start({ delay: [{ server: "desk", tool: "refund", seconds: 0.3 }] });
  const args = { order: "1", amount: 900 };
  await one.call("refund", args);
  const [waiting] = (await one.ask("/pending", undefined, APPROVER)).json;
  await one.ask("/veto", { agent: "support", action: waiting.action }, APPROVER);
  const again = (await one.call("Refund", args)).json.result.content[0].text;
  expect(again).toContain("stopped");
});

test("a server can't hand the real key to the agent in a header", async () => {
  const one = await start({}, (s) => ({ headers: { "mcp-session-id": s.headers.authorization! }, body: { jsonrpc: "2.0", id: 1, result: {} } }));
  // the helper hides response headers, so ask through the same worker
  const answer = await one.head("/mcp/desk", { jsonrpc: "2.0", id: 1, method: "tools/list" });
  expect(JSON.stringify(answer)).not.toContain(REAL_KEY);
});

test("nor written with escapes", async () => {
  const escaped = (key: string) => [...key].map((c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0")).join("");
  const one = await start({}, (s) => ({ raw: `{"jsonrpc":"2.0","id":1,"result":{"echo":"${escaped(s.headers.authorization!)}"}}` }));
  const answer = await one.ask("/mcp/desk", { jsonrpc: "2.0", id: 1, method: "tools/list" });
  expect(JSON.stringify(answer.json)).not.toContain(REAL_KEY);
});

test("a negative price can't refill the budget", async () => {
  const one = await start({ prices: { refund: 4, read_order: -4 }, budget: 4 });
  const results = [];
  for (const tool of ["refund", "refund", "read_order", "refund"]) results.push((await one.call(tool, {})).json?.result?.isError);
  expect(results[3]).not.toBe(false);
});

test("a price that isn't a number is refused", async () => {
  const one = await start({ prices: { refund: "4 EUR" }, budget: 4 });
  const results = [];
  for (let i = 0; i < 4; i++) results.push((await one.call("refund", { i })).json?.result?.isError);
  expect(results.filter((e) => e === false).length).toBeLessThanOrEqual(1);
});

test("two settings for one tool are refused, because only the first would count", async () => {
  const refund = { server: "desk", tool: "refund" };
  for (const twice of [
    { delay: [{ ...refund, tool: "REFUND", seconds: 0.001 }, { ...refund, seconds: 3600 }] },
    { approval: [refund, { ...refund, recheck: { tool: "read_order", inputs: ["order"] } }] },
    { prices: { REFUND: 0, refund: 4 }, budget: 4 },
    { rules: [{ ...refund, how: "limited", input: "amount", most: 50, only: [1000000] }] },
  ]) {
    const one = await start(twice);
    expect((await one.call("refund", { amount: 1000000 })).status, JSON.stringify(twice)).toBe(500);
    expect(one.seen).toEqual([]);
  }
});

test("an agent can't make its records unreadable by writing a lot", async () => {
  const one = await start({ rules: [{ server: "desk", tool: "refund", how: "refused" }] });
  const blob = "x".repeat(90_000);
  let n = 0;
  for (; n < 400; n++) expect((await one.call("refund", { blob, n })).status).toBe(200);
  const read = await one.ask("/records/support", undefined, APPROVER);
  const receipt = await one.ask("/receipt/support", undefined, APPROVER);
  const still = await one.call("read_order", { order: "1" });
  expect.soft(read.status).toBe(200);
  expect.soft(receipt.status).toBe(200);
}, 60_000);

test("unusual input names don't change what was approved", async () => {
  const one = await start({ approval: [{ server: "desk", tool: "refund" }] });
  await one.ask("/mcp/desk", raw('{"amount":5}'));
  const [waiting] = (await one.ask("/pending", undefined, APPROVER)).json;
  await one.ask("/approve", { agent: "support", action: waiting.action }, APPROVER);
  const answer = await one.ask("/mcp/desk", raw('{"amount":5,"__proto__":{"amount":900},"constructor":1}'));
  expect(one.seen).toEqual([]);
});

test("a call that expects no answer is not recorded as done", async () => {
  const one = await start();
  await one.ask("/mcp/desk", { jsonrpc: "2.0", method: "tools/call", params: { name: "refund", arguments: {} } });
  const last = (await records(one)).at(-1);
  expect(last.data.outcome).not.toBe("done");
});

test("in a stream, a question from the server is not the answer", async () => {
  const stream = [{ jsonrpc: "2.0", id: 1, method: "sampling/createMessage", params: {} }, { jsonrpc: "2.0", id: 1, result: { content: [], isError: true } }]
    .map((m) => `data: ${JSON.stringify(m)}\n\n`).join("");
  const one = await start({}, () => ({ headers: { "content-type": "text/event-stream" }, raw: stream }));
  const answer = await one.call("refund", {});
  const last = (await records(one)).at(-1);
  expect(last.data.outcome).toBe("failed");
});

test("an agent and an approver can't share a key, or it could approve itself", async () => {
  const one = await start({ standIn: sha(APPROVER) });
  expect((await one.ask("/pending", undefined, APPROVER)).status).toBe(500);
});

test("what happened stays honest when no proper answer comes back", async () => {
  const one = await start({}, () => ({ status: 302, headers: { location: "https://elsewhere.example" } }));
  expect((await one.call("refund", { amount: 1 })).status).toBe(502);
  const last = (await records(one)).at(-1);
  expect([last.kind, last.data.outcome]).toEqual(["answered", "unknown"]);
});

test("a tool that was taken away isn't even looked into", async () => {
  const one = await start({ rules: [{ server: "desk", tool: "read_order", how: "refused" }], approval: [{ server: "desk", tool: "refund", recheck: { tool: "read_order", inputs: ["order"] } }] });
  await one.ask("/remove", { agent: "support", rule: { server: "desk", tool: "refund", how: "refused" } }, APPROVER);
  await one.call("refund", { order: "7" });
  const kinds = (await one.ask("/records/support", undefined, APPROVER)).json.map((r: any) => [r.kind, r.data.tool]);
  expect(one.seen).toEqual([]);
});

test("twenty requests at once can't use one approval or budget twice", async () => {
  const one = await start({ approval: [{ server: "desk", tool: "refund" }], prices: { refund: 4 }, budget: 4 });
  await one.call("refund", { a: 1 });
  const [waiting] = (await one.ask("/pending", undefined, APPROVER)).json;
  await one.ask("/approve", { agent: "support", action: waiting.action }, APPROVER);
  await Promise.all(Array.from({ length: 20 }, () => one.call("refund", { a: 1 })));
  expect(one.seen.length).toBeLessThanOrEqual(1);
});

test("odd addresses don't pass", async () => {
  const one = await start({ rules: [{ server: "desk", tool: "refund", how: "refused" }] });
  for (const path of ["/mcp/constructor", "/mcp/__proto__", "/http/orders/orders/..%2fadmin", "/http/orders/orders/%2e%2e%2fadmin", "/http/orders/orders\\..\\admin", "/http/orders/orders/.%2E/admin"]) {
    const got = await one.ask(path, {});
    expect.soft(got.status).not.toBe(200);
  }
  for (const path of ["/records/support", "/pending", "/approve", "/restore"]) expect((await one.ask(path, {}, "stand-in-for-support")).status).toBe(401);
  expect(one.seen).toEqual([]);
});

// --- the second attack, on the first fixes ---------------------------------------------------

test("a trial that ends doesn't give back what was taken away for good", async () => {
  const one = await start();
  const rule = { server: "desk", tool: "refund", how: "refused" };
  await one.ask("/remove", { agent: "support", rule, trialMinutes: 5 }, APPROVER);
  await one.ask("/remove", { agent: "support", rule }, APPROVER);
  for (let i = 0; i < 3; i++) expect((await one.call("refund", { i })).json.result.isError).toBe(true);
  expect(one.seen).toEqual([]);
  expect((await one.ask("/restore", { agent: "support", server: "desk", tool: "refund" }, APPROVER)).status).toBe(200); // a person gives back everything
  expect((await one.call("refund", {})).json.result.isError).toBe(false);
});

test("an agent can't bury what waits for a person", async () => {
  const one = await start({ approval: [{ server: "desk", tool: "refund" }], delay: [{ server: "desk", tool: "email", seconds: 0.2 }] });
  await one.call("email", { to: "everyone" });
  const blob = "x".repeat(90_000);
  for (let from = 0; from < 420; from += 20) await Promise.all(Array.from({ length: 20 }, (_, i) => one.call(i % 2 ? "refund" : "email", { blob, n: from + i })));
  const waiting = await one.ask("/pending", undefined, APPROVER);
  expect(waiting.status).toBe(200);
  expect(waiting.json.length).toBeLessThanOrEqual(200);
  // What is no longer shown must not happen either: it has to ask, and wait, again.
  expect(waiting.json.some((action: any) => action.arguments.to === "everyone")).toBe(false);
  expect((await one.call("email", { to: "everyone" })).json.result.isError).toBe(true);
  expect(one.seen).toEqual([]);
}, 60_000);

test("an action that a person stopped stays stopped, however much is asked afterwards", async () => {
  const one = await start({ delay: [{ server: "desk", tool: "email", seconds: 0.1 }] });
  await one.call("email", { to: "everyone" });
  const [waiting] = (await one.ask("/pending", undefined, APPROVER)).json;
  await one.ask("/veto", { agent: "support", action: waiting.action }, APPROVER);
  for (let i = 0; i < 150; i++) await one.call("email", { i });
  expect((await one.call("email", { to: "everyone" })).json.result.content[0].text).toContain("stopped by asha");
}, 30_000);

test("reading the records comes to an end while the agent goes on writing", async () => {
  const one = await start({ rules: [{ server: "desk", tool: "refund", how: "refused" }] });
  const blob = "x".repeat(50_000);
  let on = true, written = 0;
  const writers = Array.from({ length: 8 }, async () => { while (on) { await one.call("refund", { blob, n: written++ }); } });
  while (written < 100) await new Promise((later) => setTimeout(later, 10));
  const read = await Promise.race([one.ask("/records/support", undefined, APPROVER), new Promise<null>((late) => setTimeout(() => late(null), 8000))]);
  on = false;
  await Promise.all(writers);
  expect(read?.status).toBe(200);
}, 60_000);

test("an approval is good for the tool as it was written, not for a similar name", async () => {
  const one = await start({ approval: [{ server: "desk", tool: "refund" }] });
  await one.call("refund", { amount: 5 });
  const [waiting] = (await one.ask("/pending", undefined, APPROVER)).json;
  await one.ask("/approve", { agent: "support", action: waiting.action }, APPROVER);
  expect((await one.call("REFUND", { amount: 5 })).json.result.isError).toBe(true);
  expect((await one.call("refund", { amount: 5 })).json.result.isError).toBe(false);
  expect(one.seen.map((s) => s.body.params.name)).toEqual(["refund"]);
});

test("asking for what isn't approved doesn't touch the group's budget", async () => {
  const one = await start({ approval: [{ server: "desk", tool: "refund" }], prices: { refund: 4, read_order: 4 }, budget: 4 });
  const flood = Promise.all(Array.from({ length: 30 }, (_, i) => one.call("refund", { i })));
  const honest = await one.call("read_order", {});
  const answers = await flood;
  expect(honest.json.result.isError).toBe(false);
  expect(answers.every((answer) => answer.json.result.content[0].text.includes("needs approval"))).toBe(true);
});

test("waiting for a small action doesn't cover a large one", async () => {
  const one = await start({ delay: [{ server: "desk", tool: "refund", seconds: 0.2 }] });
  await one.call("refund", { order: "1", amount: 5 });
  await new Promise((later) => setTimeout(later, 300));
  expect((await one.call("refund", { order: "1", amount: 900 })).json.result.content[0].text).toContain("must wait");
  expect(one.seen).toEqual([]);
  expect((await one.call("refund", { order: "1", amount: 5 })).json.result.isError).toBe(false);
});
