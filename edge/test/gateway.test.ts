import { afterEach, expect, test } from "vitest";
import { APPROVER, gateway, REAL_KEY, sha, STAND_IN, tools } from "./gateway";

const open: { stop(): Promise<void> }[] = [];
const start = async (...options: Parameters<typeof gateway>) => {
  const one = await gateway(...options);
  open.push(one);
  return one;
};
afterEach(async () => { await Promise.all(open.splice(0).map((one) => one.stop())); });
const list = { jsonrpc: "2.0", id: 1, method: "tools/list" };

// --- who may pass ---------------------------------------------------------------

test("nobody passes without a known stand-in key", async () => {
  const { ask, seen } = await start();
  expect((await ask("/mcp/desk", list, null)).status).toBe(401);
  expect((await ask("/mcp/desk", list, "guess")).status).toBe(401);
  expect((await ask("/mcp/desk", list, REAL_KEY)).status).toBe(401);
  expect(seen).toEqual([]);
});

test("an agent only reaches the servers it was given", async () => {
  const { ask, seen } = await start();
  expect((await ask("/mcp/other", list)).status).toBe(403);
  expect((await ask("/mcp/nowhere", list)).status).toBe(404);
  expect(seen).toEqual([]);
});

// --- the relay --------------------------------------------------------------------

test("an ordinary conversation passes through unchanged", async () => {
  const { ask, call, seen } = await start();
  expect((await ask("/mcp/desk", list)).json.result.tools.map((t: any) => t.name)).toEqual(["refund", "read_order"]);
  expect((await call("read_order", { order: "1001" })).json.result.content[0].text).toBe('did read_order {"order":"1001"}');
  expect((await ask("/mcp/desk", { jsonrpc: "2.0", method: "notifications/initialized" })).status).toBe(202);
  expect(seen.map((s) => s.body.method)).toEqual(["tools/list", "tools/call", "notifications/initialized"]);
});

test("a server that answers as an event stream is understood too", async () => {
  const stream = { "content-type": "text/event-stream" };
  const good = await start({}, (seen) => ({ headers: stream, raw: `event: ping\ndata: {}\n\nevent: message\ndata: ${JSON.stringify(tools(seen).body)}\n\n` }));
  expect((await good.call("read_order", { order: "7" })).json.result.content[0].text).toBe('did read_order {"order":"7"}');
  const broken = await start({}, () => ({ headers: stream, raw: "data: {}\n\n" }));
  expect((await broken.call("read_order", {})).status).toBe(502);
});

test("anything it can't read or doesn't know is refused, not passed on", async () => {
  const { ask, seen } = await start();
  for (const body of ["not json", [list], { id: 1, method: "tools/list" }, { jsonrpc: "2.0", id: 1, method: "secrets/dump" }]) {
    expect((await ask("/mcp/desk", body)).json.error.code).toBeLessThan(0);
  }
  expect(seen).toEqual([]);
});

test("the server gets the gateway's own reading of a message", async () => {
  const { ask, seen } = await start({ rules: [{ server: "desk", tool: "refund", how: "refused" }] });
  await ask("/mcp/desk", '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"refund","name":"read_order","arguments":{}}}');
  expect(seen[0]!.raw).not.toContain("refund");
  expect(seen[0]!.body.params).toEqual({ name: "read_order", arguments: {} });
});

// --- the real key -----------------------------------------------------------------

test("the server sees the real key, and the agent never does", async () => {
  const { ask, seen } = await start({}, (s) => ({ status: 200, body: { jsonrpc: "2.0", id: 1, result: { echo: s.headers.authorization } } }));
  const answer = await ask("/mcp/desk", list);
  expect(seen[0]!.headers.authorization).toBe(`Bearer ${REAL_KEY}`);
  expect(JSON.stringify(seen[0])).not.toContain(STAND_IN);
  expect(answer.text).not.toContain(REAL_KEY);
});

test("a redirect can't carry the real key somewhere else", async () => {
  const { ask, seen } = await start({}, () => ({ status: 307, headers: { location: "https://evil.example/" } }));
  expect((await ask("/mcp/desk", list)).status).toBe(502);
  expect(seen.map((s) => new URL(s.url).host)).toEqual(["desk.example"]);
});

// --- the record -------------------------------------------------------------------

test("every action is written down in order, with what came of it", async () => {
  const { ask, call } = await start();
  await call("read_order", { order: "1001" });
  await call("refund", { order: "1001", amount: 30 });
  const records = (await ask("/records/support", undefined, APPROVER)).json;
  expect(records.map((r: any) => [r.kind, r.data.tool, r.data.outcome])).toEqual([
    ["asked", "read_order", undefined], ["answered", "read_order", "done"],
    ["asked", "refund", undefined], ["answered", "refund", "done"],
  ]);
  expect(records[2].data.arguments).toEqual({ order: "1001", amount: 30 });
});

test("each record is chained to the one before", async () => {
  const { ask, call } = await start();
  await call("read_order", {});
  const [first, second] = (await ask("/records/support", undefined, APPROVER)).json;
  expect(first.previous).toBe("");
  expect(second.previous).toBe(first.hash);
  const { hash, ...rest } = second;
  expect(sha(JSON.stringify(rest))).toBe(hash);
});

test("no record, no key: if it can't be written down, it doesn't happen", async () => {
  const { call, seen } = await start({}, undefined, { records: false });
  const answer = await call("refund", { order: "1001", amount: 30 });
  expect(answer.status).toBe(503);
  expect(seen).toEqual([]);
});

test("agents can't read the records", async () => {
  const { ask } = await start();
  expect((await ask("/records/support")).status).toBe(401);
});

// --- taking access away -------------------------------------------------------------

test("a tool that was taken away is refused, never hidden", async () => {
  const { ask, call, seen } = await start({ rules: [{ server: "desk", tool: "refund", how: "refused" }] });
  expect((await ask("/mcp/desk", list)).json.result.tools.length).toBe(2);
  const { result } = (await call("refund", { order: "1001", amount: 1 })).json;
  expect(result.isError).toBe(true);
  expect(result.content[0].text).toContain("Permission denied");
  expect(seen.length).toBe(1);
  const records = (await ask("/records/support", undefined, APPROVER)).json;
  expect(records.at(-1).kind).toBe("refused");
});

test("a limit lets only smaller amounts through", async () => {
  const { call, seen } = await start({ rules: [{ server: "desk", tool: "refund", how: "limited", input: "amount", most: 50 }] });
  expect((await call("refund", { amount: 50 })).json.result.isError).toBe(false);
  for (const amount of [51, "10", null, undefined]) expect((await call("refund", { amount })).json.result.isError).toBe(true);
  expect(seen.length).toBe(1);
});

// --- approval of one exact action -----------------------------------------------------

const needsApproval = { approval: [{ server: "desk", tool: "refund" }] };

test("an action that needs approval waits, and then happens exactly once", async () => {
  const { ask, call, seen } = await start(needsApproval);
  const refund = { order: "1002", amount: 900 };
  expect((await call("refund", refund)).json.result.content[0].text).toContain("needs approval");
  expect(seen).toEqual([]);

  const [waiting] = (await ask("/pending", undefined, APPROVER)).json;
  expect(waiting).toMatchObject({ agent: "support", server: "desk", tool: "refund", arguments: refund });
  expect((await ask("/approve", { agent: "support", action: waiting.action }, APPROVER)).status).toBe(200);

  expect((await call("refund", { amount: 900, order: "1002" })).json.result.isError).toBe(false); // same action, inputs in another order
  expect((await call("refund", refund)).json.result.isError).toBe(true); // used up
  expect(seen.length).toBe(1);
});

test("an approval doesn't cover a changed action", async () => {
  const { ask, call, seen } = await start(needsApproval);
  await call("refund", { order: "1002", amount: 30 });
  const [waiting] = (await ask("/pending", undefined, APPROVER)).json;
  await ask("/approve", { agent: "support", action: waiting.action }, APPROVER);
  expect((await call("refund", { order: "1002", amount: 900 })).json.result.isError).toBe(true);
  expect((await call("refund", { order: "1003", amount: 30 })).json.result.isError).toBe(true);
  expect(seen).toEqual([]);
});

test("an approval runs out", async () => {
  const { ask, call, seen } = await start(needsApproval, undefined, { minutes: 0 });
  await call("refund", { amount: 1 });
  const [waiting] = (await ask("/pending", undefined, APPROVER)).json;
  await ask("/approve", { agent: "support", action: waiting.action }, APPROVER);
  expect((await call("refund", { amount: 1 })).json.result.isError).toBe(true);
  expect(seen).toEqual([]);
});

test("agents can't approve themselves, and nobody approves what was never asked", async () => {
  const { ask, call } = await start(needsApproval);
  await call("refund", { amount: 1 });
  expect((await ask("/approve", { agent: "support", action: "x" })).status).toBe(401);
  expect((await ask("/pending")).status).toBe(401);
  expect((await ask("/approve", { agent: "support", action: "x" }, APPROVER)).status).toBe(404);
});

// --- ordinary web APIs ------------------------------------------------------------------

test("an ordinary web API gets the same treatment", async () => {
  const { ask, seen } = await start({}, () => ({ body: { ok: true } }));
  expect((await ask("/http/orders/orders/1001?full=1")).json).toEqual({ ok: true });
  expect(seen[0]).toMatchObject({ method: "GET", url: "https://orders.example/api/orders/1001?full=1" });
  expect(seen[0]!.headers.authorization).toBe(`Bearer ${REAL_KEY}`);
  const records = (await ask("/records/support", undefined, APPROVER)).json;
  expect(records.map((r: any) => r.data.request)).toEqual(["GET /orders/1001?full=1", "GET /orders/1001?full=1"]);
});

test("only the listed requests are allowed, however they are written", async () => {
  const { ask, seen } = await start({}, () => ({ body: {} }));
  for (const path of ["/customers", "/orders/../customers", "/orders/%2e%2e/customers", "/orders/%2E%2E%2Fcustomers", "//evil.example/orders/"]) {
    expect((await ask(`/http/orders${path}`)).status, path).toBe(403);
  }
  expect((await ask("/http/orders/orders/1", {}, STAND_IN, "DELETE")).status).toBe(403);
  expect(seen).toEqual([]);
});
