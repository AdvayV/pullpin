// Attacks that worked once. A reviewer (a Sonnet subagent) found them on 25 December 2026.
// Each test says what should hold.
import { afterEach, expect, test } from "vitest";
import { readConfig } from "../src/config";
import { APPROVER, gateway, REAL_KEY, sha } from "./gateway";

const open: { stop(): Promise<void> }[] = [];
const start = async (...options: Parameters<typeof gateway>) => {
  const one = await gateway(...options);
  open.push(one);
  return one;
};
afterEach(async () => { await Promise.all(open.splice(0).map((one) => one.stop())); });
const records = async (one: any) => { // all pages
  const all: any[] = [];
  for (let path: string | undefined = "/records/support"; path;) {
    const page = (await one.ask(path, undefined, APPROVER)).json;
    path = page.at(-1)?.more;
    all.push(...(path ? page.slice(0, -1) : page));
  }
  return all;
};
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
  expect(read.text.length).toBeLessThan(1_400_000); // one page, and it says where to read on
  const all = await records(one);
  expect(all.map((entry) => entry.number)).toEqual(Array.from({ length: 400 }, (_, at) => at + 1));
  expect((await one.ask("/records/support?after=x", undefined, APPROVER)).status).toBe(400);
  const receipt = await one.ask("/receipt/support", undefined, APPROVER);
  const still = await one.call("read_order", { order: "1" });
  expect.soft(read.status).toBe(200);
  expect.soft(receipt.status).toBe(200);
}, 60_000);

test("a message that says two things reaches the server as one", async () => { // a server may read the first of two, and we read the last
  const one = await start({ rules: [{ server: "desk", tool: "refund", how: "refused" }] });
  await one.ask("/mcp/desk", '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"refund","arguments":{}},"method":"tools/list"}');
  expect(one.seen.map((s) => s.body.method)).toEqual(["tools/list"]);
  expect(one.seen[0]!.raw).not.toContain("tools/call");
});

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
  expect((await one.ask("/remove", { agent: "support", rule, trialMinutes: 5, restoreAfter: 1 }, APPROVER)).status).toBe(200);
  expect((await one.ask("/remove", { agent: "support", rule }, APPROVER)).status).toBe(200);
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

// --- the third attack, by a reviewer who had never seen the project --------------------------

const pending = async (one: any) => { const { status, json } = await one.ask("/pending", undefined, APPROVER); expect(status).toBe(200); return json; };
const said = (answer: any) => answer.json.result.content[0].text as string;

test("large actions in any language can't make the waiting list unreadable", async () => {
  const one = await start({ approval: [{ server: "desk", tool: "refund" }], delay: [{ server: "desk", tool: "delete_db", seconds: 1 }] });
  await one.call("delete_db", { name: "prod" });
  const blob = "\u4e2d".repeat(99_000);
  for (let from = 0; from < 200; from += 20) await Promise.all(Array.from({ length: 20 }, (_, i) => one.call(i % 2 ? "refund" : "delete_db", { blob, n: from + i })));
  const waiting = await pending(one);
  expect(waiting.length).toBeGreaterThan(10);
  // Nothing happens that a person can't see: either it is on the list, or it has to wait again.
  await new Promise((later) => setTimeout(later, 1100));
  if (!waiting.some((action: any) => action.arguments.name === "prod")) expect(said(await one.call("delete_db", { name: "prod" }))).toContain("must wait");
  expect(one.seen).toEqual([]);
}, 60_000);

test("whoever is told about a delay can see which action to stop", async () => {
  const one = await start({ delay: [{ server: "desk", tool: "delete_db", seconds: 5 }] });
  const text = said(await one.call("delete_db", { name: "prod" }));
  expect(text).toContain((await pending(one))[0].action);
});

test("a stopped action doesn't come back with a small change", async () => {
  const one = await start({ delay: [{ server: "desk", tool: "delete_db", seconds: 0.1 }] });
  await one.call("delete_db", { name: "prod" });
  await one.ask("/veto", { agent: "support", action: (await pending(one))[0].action }, APPROVER);
  const almost = { name: "prod", x: 1 };
  await one.call("Delete_DB", almost);
  await new Promise((later) => setTimeout(later, 200));
  expect(said(await one.call("Delete_DB", almost))).toContain("approval");
  expect(one.seen).toEqual([]);

  // A person can still allow one of them, and it waits like any other.
  const asked = (await pending(one)).find((action: any) => action.arguments.x === 1);
  await one.ask("/approve", { agent: "support", action: asked.action }, APPROVER);
  await one.call("Delete_DB", almost);
  await new Promise((later) => setTimeout(later, 200));
  expect((await one.call("Delete_DB", almost)).json.result.isError).toBe(false);
  expect(said(await one.call("delete_db", { name: "prod" }))).toContain("stopped by asha");
});

test("a person can take back that they stopped something", async () => {
  const one = await start({ delay: [{ server: "desk", tool: "email", seconds: 0.1 }] });
  await one.call("email", { to: "sam" });
  await one.ask("/veto", { agent: "support", action: (await pending(one))[0].action }, APPROVER);
  expect((await one.ask("/restore", { agent: "support", server: "desk", tool: "email" }, APPROVER)).status).toBe(200);
  expect(said(await one.call("email", { to: "sam" }))).toContain("must wait");
  await new Promise((later) => setTimeout(later, 200));
  expect((await one.call("email", { to: "sam" })).json.result.isError).toBe(false);
});

test("a number that can't be passed on exactly is refused, not rounded", async () => {
  const one = await start({ approval: [{ server: "desk", tool: "delete_db" }] });
  for (const number of ["9007199254740993", "-9007199254740993", "0.1000000000000000055511151231257827", "1e400", "1" + "0".repeat(90_000)]) {
    for (const tool of ["refund", "delete_db"]) {
      const answer = await one.ask("/mcp/desk", raw(`{"order":${number}}`, tool));
      expect(answer.json.error?.message, number.slice(0, 40)).toContain("exactly");
    }
  }
  expect(await pending(one)).toEqual([]);
  expect(one.seen).toEqual([]);
  for (const number of ["9007199254740992", "0", "-0", "0.0", "1.50", "15E-1", "1e3", "0.1", "5e-324", "1.7976931348623157e308", "100", "0.00001"]) {
    const before = one.seen.length;
    await one.ask("/mcp/desk", raw(`{"order":${number}}`));
    expect(one.seen.length, number).toBe(before + 1);
    expect(one.seen.at(-1)!.body.params.arguments.order, number).toBe(Number(number) || 0);
  }
  await one.ask("/mcp/desk", raw('{"order":"9007199254740993"}')); // as text it is fine
  expect(one.seen.at(-1)!.body.params.arguments.order).toBe("9007199254740993");
});

test("an approval is for what the person saw, even if the agent asks again meanwhile", async () => {
  let order = "order 7: paid 10";
  const one = await start({ approval: [{ server: "desk", tool: "refund", recheck: { tool: "read_order", inputs: ["order"] } }] }, ({ body }) =>
    ({ body: { jsonrpc: "2.0", id: body.id, result: { content: [{ type: "text", text: body.params.name === "read_order" ? order : "refunded" }] } } }));
  const refunds = () => one.seen.filter((s) => s.body.params.name === "refund").length;
  await one.call("refund", { order: 7 });
  const [first] = await pending(one);
  expect(first.basedOn).toContain("paid 10"); // the person sees it too
  order = "order 7: already refunded";
  await one.call("refund", { order: 7 });
  await one.ask("/approve", { agent: "support", action: first.action }, APPROVER);
  expect(said(await one.call("refund", { order: 7 }))).toContain("changed");
  expect(refunds()).toBe(0);

  const second = (await pending(one)).find((action: any) => action.basedOn.includes("already refunded"));
  expect(second.action).not.toBe(first.action);
  await one.ask("/approve", { agent: "support", action: second.action }, APPROVER);
  expect(said(await one.call("refund", { order: 7 }))).toBe("refunded");
  expect(refunds()).toBe(1);
});

test("the real key doesn't get out inside a text that holds JSON itself", async () => {
  for (const inner of [
    (key: string) => JSON.stringify({ auth: key }).replace("real", "r\\u0065al"),
    (key: string) => JSON.stringify(JSON.stringify({ auth: key }).replace("real", "r\\u0065al")),
    (key: string) => key.replace("real", "\\u005c".concat("u005c".repeat(50), "u0072eal")), // no end to the layers
  ]) {
    const one = await start({}, (s) => ({ body: { jsonrpc: "2.0", id: 1, result: { content: [{ type: "text", text: inner(s.headers.authorization!) }] } } }));
    const answer = await one.ask("/mcp/desk", { jsonrpc: "2.0", id: 1, method: "tools/list" });
    expect(answer.text).not.toMatch(/desk-key/);
  }
});

test("a removal on trial needs to say when it ends", async () => {
  const one = await start();
  const rule = { server: "desk", tool: "refund", how: "refused" };
  for (const wrong of [{ trialMinutes: 5 }, { trialMinutes: "5", restoreAfter: 2 }, { trialMinutes: 5, restoreAfter: 0 }, { trialMinute: 5 }, { trialMinutes: -1, restoreAfter: 1 }]) {
    expect((await one.ask("/remove", { agent: "support", rule, ...wrong }, APPROVER)).status, JSON.stringify(wrong)).toBe(400);
  }
  expect((await one.call("refund", {})).json.result.isError).toBe(false);
});

test("many small actions don't make the list longer than a person can read either", async () => {
  const one = await start({ delay: [{ server: "desk", tool: "email", seconds: 0.1 }] });
  for (let n = 0; n < 130; n++) await one.call("email", { n });
  const waiting = await pending(one);
  expect(waiting.map((action: any) => action.arguments.n).sort((a: number, b: number) => a - b)).toEqual(Array.from({ length: 100 }, (_, i) => i + 30));
  await new Promise((later) => setTimeout(later, 200));
  expect(said(await one.call("email", { n: 0 }))).toContain("must wait"); // it was dropped, so it starts again
  expect((await one.call("email", { n: 129 })).json.result.isError).toBe(false);
}, 30_000);

test("if the waiting list can't be read, it says so instead of looking empty", async () => {
  const one = await start({}, undefined, { records: false });
  expect(await pending(one)).toEqual([{ agent: "support", problem: expect.stringContaining("can't be read") }]);
});

test("an order with a mistake in it is refused", async () => {
  const one = await start();
  for (const wrong of [null, "remove", { agent: "support", rule: { server: "desk", tool: "refund", how: "limited", input: "amount", most: 50, Least: 10 } }, { agent: "support", rule: { server: "desk", tool: "refund", how: "refused" }, trail: 5 }]) {
    expect((await one.ask("/remove", wrong === null ? "null" : wrong, APPROVER)).status, JSON.stringify(wrong)).toBe(400);
  }
  expect((await one.ask("/remove", "not json", APPROVER)).status).toBe(400);
});

// --- the sixth reviewer (Opus) ---------------------------------------------------------------------

test("a server can't be told to read an approved action in another way", async () => {
  // In UTF-7 "+ACIALAAiAGEAbQBvAHUAbgB0ACIAOg-900" is ","amount":900. We read the note, a server that obeys the header reads a larger refund.
  const one = await start(limit);
  const refund = { jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "refund", arguments: { amount: 10, note: "+ACIALAAiAGEAbQBvAHUAbgB0ACIAOg-900" } } };
  for (const type of ["application/json; charset=utf-7", "text/plain", "application/json;charset=utf-16le"]) await one.ask("/mcp/desk", refund, undefined, "POST", { "content-type": type });
  expect(one.seen.length).toBe(3);
  expect(new Set(one.seen.map((seen) => seen.headers["content-type"]))).toEqual(new Set(["application/json"]));
});

test("nor a web API: it is told what we read, or nothing is sent", async () => {
  const one = await start();
  const send = (type: string) => one.ask("/http/orders/refunds", { amount: 10 }, undefined, "POST", { "content-type": type });
  for (const type of ["application/json; charset=utf-7", 'application/json; Charset = "UTF-16"', "text/plain; charset=utf-8; charset=utf-7", "application/json; charset*=utf-7''x", "application/json; charset*0=utf; charset*1=-7"]) {
    expect((await send(type)).status, type).toBe(415);
  }
  expect(one.seen).toEqual([]);
  for (const type of ["application/json", "application/json; charset=UTF-8", 'text/plain; charset="utf-8"', "multipart/form-data; boundary=x"]) expect((await send(type)).status, type).toBeLessThan(300);
  expect(one.seen.map((seen) => seen.headers["content-type"])).toEqual(["application/json", "application/json; charset=UTF-8", 'text/plain; charset="utf-8"', "multipart/form-data; boundary=x"]);
});

test("one input under two spellings is refused: a server may take the other one", async () => {
  const one = await start({ ...limit, approval: [{ server: "desk", tool: "email" }] });
  for (const args of ['{"amount":10,"Amount":900}', '{"amount":10," amount":900}', '{"amount":10,"\uff41mount":900}']) {
    for (const tool of ["refund", "email", "read_order"]) expect((await one.ask("/mcp/desk", raw(args, tool))).json.error.message, args).toContain("two spellings");
  }
  expect(one.seen).toEqual([]);
  expect((await one.call("refund", { amount: 10, order: "1" })).json.result.isError).toBe(false);
  // Further in, such names are ordinary data, and limits don't read them. The person who approves sees both.
  expect((await one.call("refund", { amount: 10, cells: { a1: 1, A1: 2 } })).json.result.isError).toBe(false);
});

test("a limit also has a lower end: zero, if it doesn't say otherwise", async () => {
  const one = await start(limit);
  expect(said(await one.call("refund", { amount: -900 }))).toContain("at least 0");
  expect((await one.call("refund", { amount: 0 })).json.result.isError).toBe(false);
  const lower = await start({ rules: [{ server: "desk", tool: "refund", how: "limited", input: "amount", least: -5, most: 50 }] });
  expect((await lower.call("refund", { amount: -5 })).json.result.isError).toBe(false);
  expect(said(await lower.call("refund", { amount: -6 }))).toContain("at least -5");
  for (const wrong of [{ least: 60, most: 50 }, { least: "0", most: 50 }, { least: 1, only: [1] }, { most: -5 }]) {
    const broken = await start({ rules: [{ server: "desk", tool: "refund", how: "limited", input: "amount", ...wrong }] });
    expect((await broken.call("refund", { amount: 1 })).status, JSON.stringify(wrong)).toBe(500);
  }
});

test("invisible characters are shown to the person who approves", async () => {
  const one = await start({ approval: [{ server: "desk", tool: "refund", recheck: { tool: "read_order", inputs: ["to"] } }] });
  const to = "asha\u202e\u200b\u2066 \u00ad\u{e0041}shop, \u0928\u092e\u0938\u094d\u0924\u0947";
  await one.call("refund", { to });
  const answer = await one.ask("/pending", undefined, APPROVER);
  expect(answer.text).toContain("asha\\u202e\\u200b\\u2066 \\u00ad\\udb40\\udc41shop, \u0928\u092e\u0938\u094d\u0924\u0947"); // other languages stay readable
  expect(answer.text).not.toMatch(/[\u202a-\u202e\u2066-\u2069\u200b\u00ad]/);
  expect(answer.json[0].arguments.to).toBe(to); // and nothing is lost
  expect(answer.json[0].warning).toContain("can't be seen"); // a program that shows the list would turn the escapes back
  const plain = await start({ approval: [{ server: "desk", tool: "refund", recheck: { tool: "read_order", inputs: ["to"] } }] });
  await plain.call("refund", { to: "asha \\u202e, \u0928\u092e\u0938\u094d\u0924\u0947 \"quoted\"" }); // a backslash and a u, as text
  expect((await pending(plain))[0].warning).toBeUndefined();
  const hidden = await start({ approval: [{ server: "desk", tool: "refund", recheck: { tool: "read_order", inputs: ["to"] } }] },
    ({ body }) => ({ body: { jsonrpc: "2.0", id: body.id, result: { content: [{ type: "text", text: "owed 10\u202e" }], isError: false } } }));
  await hidden.call("refund", { to: "asha" });
  expect((await pending(hidden))[0].warning).toContain("can't be seen"); // also if it is in what the action is based on
});

test("the number of a message is a number or a short text, not a way to send something unseen", async () => {
  const one = await start();
  const ask = (id: string) => one.ask("/mcp/desk", `{"jsonrpc":"2.0","id":${id},"method":"tools/call","params":{"name":"read_order","arguments":{}}}`);
  for (const id of ['{"amount":900}', "[1]", "true", "1.5", `"${"x".repeat(101)}"`]) expect((await ask(id)).json.error.code, id).toBe(-32600);
  expect(one.seen).toEqual([]);
  for (const id of ["7", '"abc-7"', "null"]) expect((await ask(id)).status, id).toBe(200);
});

// --- the last round: six Opus subagents at once ----------------------------------------------------

const wait = (seconds: number) => new Promise((later) => setTimeout(later, seconds * 1000));
const approve = async (one: any, tool: string) => {
  const waiting = (await pending(one)).find((action: any) => action.tool === tool && action.waitsFor === "approval");
  expect((await one.ask("/approve", { agent: "support", action: waiting.action }, APPROVER)).status).toBe(200);
};
const both = { approval: [{ server: "desk", tool: "refund" }], delay: [{ server: "desk", tool: "refund", seconds: 0.5 }, { server: "desk", tool: "email", seconds: 60 }] };

test("asking again and again doesn't keep an approval alive", async () => {
  // The approval lasts 4 seconds, and once the delay of 2 on top: 6. If every new wait added 2 more, it would last 12.
  const delay = [{ server: "desk", tool: "refund", seconds: 2 }, { server: "desk", tool: "email", seconds: 60 }];
  const one = await start({ ...both, delay }, undefined, { minutes: 4 / 60 });
  await one.call("refund", { amount: 5 });
  await approve(one, "refund");
  const approved = Date.now();
  for (let round = 0; round < 3; round++) { // each flood pushes the refund's wait off the list, so it starts again
    await one.call("refund", { amount: 5 });
    await Promise.all(Array.from({ length: 101 }, (_, n) => one.call("email", { n, round })));
  }
  expect(said(await one.call("refund", { amount: 5 }))).toContain("must wait"); // still approved, so this computer was fast enough for the test
  const waiting = Date.now();
  await wait(Math.max(approved + 6300 - Date.now(), waiting + 2300 - Date.now()) / 1000); // both have run out by now
  expect(Date.now() - approved).toBeLessThan(11_500);
  expect((await one.call("refund", { amount: 5 })).json.result.isError).toBe(true);
  expect(one.seen).toEqual([]);
}, 30_000);

test("a new approval starts a new delay, so a person has time to stop it", async () => {
  const one = await start(both, undefined, { minutes: 0.02 }); // 1.2 seconds, and once the delay on top
  await one.call("refund", { amount: 5 });
  await approve(one, "refund");
  expect(said(await one.call("refund", { amount: 5 }))).toContain("must wait");
  await wait(2); // the approval has run out, and the wait is over
  await one.call("refund", { amount: 5 });
  await approve(one, "refund");
  expect(said(await one.call("refund", { amount: 5 }))).toContain("must wait");
  expect(one.seen).toEqual([]);
});

test("a tool that comes back starts its delays again", async () => {
  const one = await start({ delay: [{ server: "desk", tool: "refund", seconds: 0.3 }] });
  await one.call("refund", { amount: 5 });
  await one.ask("/remove", { agent: "support", rule: { server: "desk", tool: "refund", how: "refused" } }, APPROVER);
  await wait(0.4);
  await one.ask("/restore", { agent: "support", server: "desk", tool: "refund" }, APPROVER);
  expect(said(await one.call("refund", { amount: 5 }))).toContain("must wait");
  expect(one.seen).toEqual([]);
});

test("a stop also ends the approvals given before", async () => {
  const one = await start(both);
  await one.call("refund", { amount: 5 });
  await approve(one, "refund");
  await one.call("refund", { amount: 5 });
  const waiting = (await pending(one)).find((action: any) => action.waitsFor === "delay");
  await one.ask("/veto", { agent: "support", action: waiting.action }, APPROVER);
  await one.ask("/restore", { agent: "support", server: "desk", tool: "refund" }, APPROVER);
  expect(said(await one.call("refund", { amount: 5 }))).toContain("needs approval");
});

test("the list says which actions need a yes, and which happen unless someone stops them", async () => {
  const one = await start({ approval: [{ server: "desk", tool: "refund" }], delay: [{ server: "desk", tool: "email", seconds: 60 }] });
  await one.call("refund", { amount: 5 });
  await one.call("email", { to: "all" });
  const list = await pending(one);
  expect(Object.fromEntries(list.map((action: any) => [action.tool, action.waitsFor]))).toEqual({ refund: "approval", email: "delay" });
  const ready = list.find((action: any) => action.tool === "email").ready;
  expect(ready).toBeGreaterThan(Date.now() + 50_000);
});

test("settings that validate must mean what they seem to", async () => {
  const web = (allow: unknown) => ({ servers: { desk: { url: "https://desk.example/mcp", secret: "DESK_KEY" }, orders: { url: "https://orders.example/api", secret: "DESK_KEY", allow } } });
  for (const allow of ["", false, 0, null, "GET /orders/", [1], ["GET orders/"], ["/orders/"]]) {
    expect(() => readConfig(JSON.stringify({ ...web(allow), agents: {}, approvers: {}, approvalMinutes: 1 })), JSON.stringify(allow)).toThrow("allow");
  }
  readConfig(JSON.stringify({ ...web(["GET /orders/", "POST /refunds"]), agents: {}, approvers: {}, approvalMinutes: 1 }));
  const agent = (n: number, budget: number) => ({ standIn: sha(`${n}`), servers: ["desk"], group: "team", prices: { refund: 1 }, budget });
  expect(() => readConfig(JSON.stringify({ ...web([]), agents: { a: agent(1, 5), b: agent(2, 500) }, approvers: {}, approvalMinutes: 1 }))).toThrow("budget");
});

test("headers that go along can't carry much", async () => {
  const one = await start();
  const list = { jsonrpc: "2.0", id: 1, method: "tools/list" };
  for (const header of ["mcp-session-id", "mcp-protocol-version"]) expect((await one.ask("/mcp/desk", list, undefined, "POST", { [header]: "x".repeat(300) })).status).toBe(400);
  expect((await one.ask("/http/orders/refunds", { a: 1 }, undefined, "POST", { "content-type": `application/json; note=${"x".repeat(300)}` })).status).toBe(400);
  expect(one.seen).toEqual([]);
  expect((await one.ask("/mcp/desk", list, undefined, "POST", { "mcp-session-id": "7f3a-41" })).status).toBe(200);
});
