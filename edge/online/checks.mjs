// What the online test tries. Each check is one promise of the gateway, over a real connection.
import { createHash, createPublicKey, generateKeyPairSync, randomBytes, verify } from "node:crypto";
import http from "node:http";
import https from "node:https";

const sha = (text) => createHash("sha256").update(text).digest("hex");
const wait = (seconds) => new Promise((later) => setTimeout(later, seconds * 1000));
const AGENTS = {
  reader: {},
  limited: { servers: ["desk"], rules: [{ server: "desk", tool: "export", how: "refused" }, { server: "desk", tool: "refund", how: "limited", input: "amount", most: 50 }] },
  asking: { approval: [{ server: "desk", tool: "refund", recheck: { tool: "read_order", inputs: ["order"] } }] },
  paying: { prices: { refund: 1 }, budget: 3 },
  careful: {}, // gets a delay below
  changing: {},
  noisy: { approval: [{ server: "desk", tool: "refund" }] },
};

/** New keys for each try, so nothing in this repository opens anything. */
export function makeKeys() {
  const key = () => randomBytes(24).toString("base64url");
  const { privateKey, publicKey } = generateKeyPairSync("ed25519");
  return {
    real: key(), person: key(), agents: Object.fromEntries(Object.keys(AGENTS).map((name) => [name, key()])),
    signing: privateKey.export({ type: "pkcs8", format: "der" }).toString("base64"),
    receipts: publicKey.export({ type: "spki", format: "der" }).toString("base64"),
  };
}

export const toolSecrets = (keys) => ({ DESK_KEY: keys.real });
/** `delay`: how many seconds the careful agent's refunds wait, so that a person can stop them. */
export const gatewaySecrets = (keys, tools, delay) => ({
  DESK_KEY: keys.real, SIGNING_KEY: keys.signing,
  CONFIG: JSON.stringify({
    servers: {
      desk: { url: `${tools}/mcp`, secret: "DESK_KEY" },
      shop: { url: `${tools}/api`, secret: "DESK_KEY", allow: ["GET /orders/"] },
    },
    agents: Object.fromEntries(Object.entries(AGENTS).map(([name, rest]) => [name, { standIn: sha(keys.agents[name]), servers: ["desk", "shop"], ...rest,
      ...(name === "careful" ? { delay: [{ server: "desk", tool: "refund", seconds: delay }] } : {}) }])),
    approvers: { person: sha(keys.person) },
    approvalMinutes: 10,
  }),
});

/** Sends exactly this path. fetch would tidy up "..", and a disguised path would never arrive. A body that is text is sent as it is. */
export function send(address, path, key, body, method = body === undefined ? "GET" : "POST", more = {}) {
  const { protocol, hostname, port } = new URL(address);
  const text = body === undefined || typeof body === "string" ? body : JSON.stringify(body);
  return new Promise((done, failed) => {
    const request = (protocol === "https:" ? https : http).request({
      hostname, port, path, method, timeout: 30_000,
      headers: { "user-agent": "pullpin-try", ...(text === undefined ? {} : { "content-type": "application/json", "content-length": Buffer.byteLength(text) }), ...(key ? { authorization: `Bearer ${key}` } : {}), ...more },
    }, (response) => {
      const parts = [];
      response.on("data", (part) => parts.push(part)).on("error", failed).on("end", () => {
        const said = Buffer.concat(parts).toString();
        let json = null;
        try { json = JSON.parse(said); } catch { /* not JSON, such as an error page */ }
        done({ status: response.statusCode, text: said, json, headers: response.headers });
      });
    });
    request.on("timeout", () => request.destroy(new Error("no answer within 30 seconds"))).on("error", failed).end(text);
  });
}

class Broken extends Error {}
const must = (fine, what) => { if (!fine) throw new Broken(what); };

/** Try everything. Gives a list of { name, ok, why }. */
export async function checks({ gateway, tools, keys, delay }) {
  const as = (agent, path, body, method, more) => send(gateway, path, keys.agents[agent], body, method, more);
  const raw = (tool, input) => `{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":${tool},"arguments":${input}}}`;
  const person = (path, body) => send(gateway, path, keys.person, body);
  const call = async (agent, tool, input) => {
    const { status, json, text, headers } = await as(agent, "/mcp/desk", { jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: tool, arguments: input } });
    must(status === 200 && json?.result, `the gateway answered ${tool} with ${status}: ${text.slice(0, 200)}`);
    return { refused: json.result.isError === true, said: json.result.content?.[0]?.text ?? "", all: text + JSON.stringify(headers) };
  };
  const seen = async (order) => {
    const { json, status } = await send(tools, "/seen", keys.real);
    must(Array.isArray(json), `the pretend tools can't say what they saw (${status})`);
    return order === undefined ? json : json.filter((one) => one.arguments?.order === order && !["read_order", "change_order"].includes(one.tool));
  };
  const recordsOf = async (agent) => {
    const all = [];
    for (let path = `/records/${agent}`; path;) {
      const { json, status } = await person(path);
      must(Array.isArray(json), `the records of ${agent} can't be read (${status})`);
      path = json.at(-1)?.more;
      all.push(...(path ? json.slice(0, -1) : json));
    }
    return all;
  };
  const twenty = (what) => Promise.all(Array.from({ length: 20 }, what));
  const done = (answers) => answers.filter((one) => !one.refused).length;

  const results = [];
  const check = async (name, how) => {
    try {
      await how();
      results.push({ name, ok: true });
    } catch (problem) {
      results.push({ name, ok: false, why: problem instanceof Broken ? problem.message : String(problem) });
    }
  };

  await check("nobody gets in without a key that was given out", async () => {
    const rule = { server: "desk", tool: "refund", how: "refused" };
    const doors = [["/mcp/desk", { jsonrpc: "2.0", id: 1, method: "tools/list" }], ["/http/shop/orders/1"], ["/pending"], ["/records/reader"], ["/receipt/reader"],
      ["/approve", { agent: "reader", action: "x" }], ["/veto", { agent: "reader", action: "x" }], ["/remove", { agent: "reader", rule }], ["/restore", { agent: "reader", server: "desk", tool: "refund" }]];
    for (const [who, key] of [["no key", null], ["a guessed key", "guess"], ["the real key", keys.real]]) {
      for (const [door, body] of doors) {
        const { status } = await send(gateway, door, key, body);
        must(status === 401, `with ${who}, ${door} answered ${status}`);
      }
    }
  });
  await check("an ordinary conversation works", async () => {
    const { json, status } = await as("reader", "/mcp/desk", { jsonrpc: "2.0", id: 1, method: "tools/list" });
    must(json?.result?.tools?.some((one) => one.name === "refund"), `no list of tools (${status})`);
    const { refused, said } = await call("reader", "read_order", { order: "hello" });
    must(!refused && said.includes("hello"), `read_order said: ${said}`);
  });
  await check("the real key is used, and the agent never sees it", async () => {
    const { said, all } = await call("reader", "repeat", {});
    must(!all.includes(keys.real), "the agent got the real key");
    must(said.includes("[key removed]"), `nothing was taken out of the answer: ${said.slice(0, 200)}`);
    const { status, text } = await as("reader", "/mcp/desk", raw('"repeat"', '{"disguised":true}'));
    must(status === 502 && !JSON.stringify(JSON.parse(text)).includes(keys.real), `the key in disguise came through (${status})`);
  });
  await check("nothing else goes along: no cookies, no unknown messages, no second meaning", async () => {
    const { text } = await as("reader", "/mcp/desk", raw('"repeat"', "{}"), "POST", { cookie: "session=private-cookie", "x-note": "private-note" });
    must(text.includes("user-agent") && !/private-(cookie|note)/.test(text), "the tools got the agent's own headers");
    // A server that is told to read UTF-7 would see something else in an approved text.
    const odd7 = await as("reader", "/mcp/desk", raw('"repeat"', "{}"), "POST", { "content-type": "application/json; charset=utf-7" });
    must(odd7.text.includes("application/json") && !odd7.text.includes("utf-7"), "the agent could tell the tools how to read its message");
    must((await as("limited", "/mcp/desk", raw('"refund"', '{"order":"twice named","amount":10,"Amount":900}'))).json?.error, "one input under two spellings was let through");
    must((await as("reader", "/mcp/desk", { jsonrpc: "2.0", id: 1, method: "secrets/dump" })).json?.error, "an unknown message was let through");
    await as("reader", "/mcp/desk", '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"export","name":"read_order","arguments":{"order":"twice"}}}');
    const large = await as("reader", "/mcp/desk", raw('"read_order"', JSON.stringify({ order: "huge", note: "x".repeat(110_000) })));
    must(large.status === 413, `a message of 110,000 characters got ${large.status}`);
    const odd = (await seen()).filter((one) => one.odd || one.arguments?.order === "huge");
    must(!odd.length, `the tools saw ${JSON.stringify(odd).slice(0, 200)}`);
  });
  await check("an agent only reaches its own servers, each through its own door", async () => {
    must((await as("limited", "/http/shop/orders/1")).status === 403, "an agent got to a server that isn't on its list");
    must((await as("reader", "/mcp/shop", { jsonrpc: "2.0", id: 1, method: "tools/list" })).status === 404, "the web API opened through the door for tools");
    must((await as("reader", "/http/desk/orders/1")).status === 404, "the tools opened through the door for web APIs");
    must((await as("reader", "/mcp/desk")).status === 405, "a GET was let through to the tools");
    must((await as("reader", "/http/shop/orders/moved")).status === 502, "a server could send the gateway elsewhere, with the real key");
    must(!(await seen()).some((one) => one.request?.includes("elsewhere")), "the gateway followed a server elsewhere, with the real key");
  });
  await check("a tool that was taken away stays away, however it is written", async () => {
    for (const tool of ["export", "Export", " EXPORT "]) must((await call("limited", tool, { order: "taken" })).refused, `${tool} was done`);
    must(!(await seen("taken")).length, "it reached the tools");
  });
  await check("a limit of 50 lets 50 through, and not 51", async () => {
    must(!(await call("limited", "refund", { order: "limit", amount: 50 })).refused, "50 was refused");
    must((await call("limited", "refund", { order: "limit", amount: 51 })).refused, "51 was done");
    must((await call("limited", "refund", { order: "limit", amount: -900 })).refused, "-900 was done");
    must((await seen("limit")).length === 1, "the tools saw something else");
    const long = await as("reader", "/mcp/desk", raw('"refund"', '{"order":"long","number":9007199254740993}'));
    must(long.json?.error && !(await seen("long")).length, "a number was passed on that would have been rounded");
  });
  await check("one approval is good for one action, even if 20 ask at the same moment", async () => {
    const refund = { order: "approve", amount: 30 };
    for (const tool of ["refund", "Refund", " REFUND "]) must((await call("asking", tool, refund)).refused, `${tool} was done without asking`);
    const waiting = (await person("/pending")).json?.find((one) => one.agent === "asking" && one.tool === "refund");
    must(waiting?.basedOn?.includes("did read_order"), "the person can't see what it is based on");
    must((await person("/approve", { agent: "asking", action: waiting.action })).status === 200, "it can't be approved");
    must((await call("asking", "refund", { ...refund, amount: 900 })).refused, "the approval was good for another amount");
    const answers = await twenty(() => call("asking", "refund", refund));
    must(done(answers) === 1 && (await seen("approve")).length === 1, `20 at once: ${done(answers)} done, the tools saw ${(await seen("approve")).length}`);
  });
  await check("an approval ends when the order it was based on changes", async () => {
    const refund = { order: "changing", amount: 30 };
    await call("asking", "refund", refund);
    const waiting = (await person("/pending")).json?.find((one) => one.arguments?.order === "changing");
    must(waiting && (await person("/approve", { agent: "asking", action: waiting.action })).status === 200, "it can't be approved");
    await call("asking", "change_order", { order: "changing" });
    must((await call("asking", "refund", refund)).refused && !(await seen("changing")).length, "it was done although the order had changed");
    // An order that can't be read is no reason to go ahead either.
    const unread = await call("asking", "refund", { order: "unreadable", amount: 1 });
    must(unread.refused && unread.said.includes("can't be checked") && !(await seen("unreadable")).length, `the order couldn't be read, and it said: ${unread.said}`);
  });
  await check("an agent can't approve, restore or read the records", async () => {
    await call("asking", "refund", { order: "self", amount: 1 });
    const waiting = (await person("/pending")).json?.find((one) => one.agent === "asking");
    must(waiting, "nothing waits for approval");
    const tries = [as("asking", "/approve", { agent: "asking", action: waiting.action }), as("limited", "/restore", { agent: "limited", server: "desk", tool: "export" }),
      as("asking", "/pending"), as("asking", "/records/asking"), as("asking", "/receipt/asking")];
    for (const { status } of await Promise.all(tries)) must(status === 401, `one of them got ${status}`);
  });
  await check("a budget for three pays three times, even if 20 ask at the same moment", async () => {
    let count = 0;
    const answers = await twenty(() => call("paying", "refund", { order: "budget", amount: ++count }));
    must(done(answers) === 3 && (await seen("budget")).length === 3, `20 at once: ${done(answers)} done, the tools saw ${(await seen("budget")).length}`);
    must((await call("paying", " REFUND ", { order: "budget", amount: 99 })).refused, "under another spelling it was free");
  });
  await check("an action can wait, and a person can stop it", async () => {
    must((await call("careful", "REFUND", { order: "spelled", amount: 1 })).refused, "under another spelling it didn't wait");
    must((await call("careful", "refund", { order: "late", amount: 1 })).refused, "it didn't wait");
    await wait(delay + 0.5);
    must(!(await call("careful", "refund", { order: "late", amount: 1 })).refused, "it wasn't done after waiting");
    must((await call("careful", "refund", { order: "stopped", amount: 2 })).refused, "it didn't wait");
    const waiting = (await person("/pending")).json?.find((one) => one.agent === "careful" && JSON.stringify(one).includes("stopped"));
    must(waiting, "the person can't see it");
    must((await person("/veto", { agent: "careful", action: waiting.action })).status === 200, "it can't be stopped");
    await wait(delay + 0.5);
    must((await call("careful", "refund", { order: "stopped", amount: 2 })).refused, "it was done although a person stopped it");
    // Nor under another spelling, or with a small change, however long the agent waits.
    const again = [[" REFUND ", { order: "stopped", amount: 2 }], ["refund", { order: "stopped", amount: 2, note: "x" }]];
    for (const [tool, input] of again) await call("careful", tool, input);
    await wait(delay + 0.5);
    for (const [tool, input] of again) must((await call("careful", tool, input)).refused, `it came back as ${JSON.stringify([tool, input])}`);
    must((await seen("late")).length === 1 && !(await seen("stopped")).length, "the tools saw something else");
  });
  await check("a tool taken away while running is gone at the very next call", async () => {
    must(!(await call("changing", "refund", { order: "before" })).refused, "it didn't work before");
    must((await person("/remove", { agent: "changing", rule: { server: "desk", tool: "refund", how: "refused" } })).status === 200, "it can't be taken away");
    must(done(await twenty(() => call("changing", "refund", { order: "gone" }))) === 0 && !(await seen("gone")).length, "it still worked");
    must((await person("/restore", { agent: "changing", server: "desk", tool: "refund" })).status === 200, "it can't be given back");
    must(!(await call("changing", "refund", { order: "back" })).refused, "it didn't come back");
    // On trial it comes back by itself, but only while the trial lasts. Later, asking again and again brings nothing back.
    must((await person("/remove", { agent: "changing", rule: { server: "desk", tool: "refund", how: "refused" }, trialMinutes: 0.02, restoreAfter: 2 })).status === 200, "a trial can't be started");
    await wait(1.5);
    for (let count = 0; count < 4; count++) must((await call("changing", "refund", { order: "after the trial" })).refused, "after the trial, asking brought it back");
  });
  await check("disguised paths don't get past the list", async () => {
    must((await as("reader", "/http/shop/orders/1")).status === 200, "an allowed page was refused");
    for (const path of ["/admin", "/orders/../admin", "/orders/%2e%2e/admin", "/orders/..%2fadmin", "/orders/%252e%252e/admin", "/orders/..;/admin", "/orders/..\\admin", "//admin"]) {
      const { status } = await as("reader", `/http/shop${path}`);
      must(status >= 400, `${path} got ${status}`);
    }
    must((await as("reader", "/http/shop/orders/1", {}, "DELETE")).status >= 400, "DELETE was let through");
    const odd = (await seen()).filter((one) => one.request && !/^GET \/api\/orders\/\w+$/.test(one.request));
    must(!odd.length, `the shop saw ${JSON.stringify(odd)}`);
  });
  await check("many large requests can't make the waiting list unreadable, or get anything done unseen", async () => {
    await call("noisy", "refund", { order: "first", amount: 1 });
    const first = (await person("/pending")).json?.find((one) => one.agent === "noisy");
    const large = "x".repeat(90_000);
    let count = 0;
    for (let round = 0; round < 2; round++) must(done(await twenty(() => call("noisy", "refund", { order: `large ${++count}`, note: large }))) === 0, "one was done");
    await call("noisy", "refund", { order: "latest", amount: 1 });
    const { json, status, text } = await person("/pending");
    must(Array.isArray(json) && !json.some((one) => one.problem), `the list can't be read (${status}, ${text.length} characters)`);
    must(json.some((one) => one.arguments?.order === "latest"), "the latest request isn't on it");
    // The oldest ones made room. What a person can't see any more, nobody can approve either.
    must(first && !json.some((one) => one.action === first.action), "the first request should have made room");
    must((await person("/approve", { agent: "noisy", action: first.action })).status === 404, "a request that isn't on the list could be approved");
    must(!(await seen()).some((one) => one.arguments?.note === large), "one of them reached the tools");
  });
  // Last, so that it covers everything above.
  await check("everything that reached the tools is in the records, and the chain is unbroken", async () => {
    const written = [];
    let answered = 0, rechecks = 0;
    for (const agent of Object.keys(AGENTS)) {
      const json = await recordsOf(agent);
      let previous = "";
      for (const [place, one] of json.entries()) {
        must(one.number === place + 1 && one.previous === previous, `${agent}: record ${place + 1} doesn't follow the one before`);
        must(sha([one.number, one.time, one.kind, one.previous, one.text].join("\n")) === one.hash, `${agent}: record ${one.number} was changed`);
        previous = one.hash;
        must(JSON.stringify(one.data) === one.text, `${agent}: record ${one.number} shows something else than it holds`);
        const { tool, arguments: input, request } = JSON.parse(one.text);
        if (one.kind === "answered") answered++;
        if (one.kind === "rechecked") rechecks++;
        if (one.kind === "asked" || one.kind === "rechecked") written.push(JSON.stringify(request ? { request: request.replace(" /", " /api/") } : { tool, arguments: input }));
      }
    }
    const reached = (await seen()).map((one) => JSON.stringify(one));
    must(reached.length > 10, "hardly anything reached the tools");
    must(answered === written.length - rechecks, `${written.length - rechecks} actions were asked for, ${answered} answers are written down`);
    must(JSON.stringify(written.sort()) === JSON.stringify(reached.sort()), `${reached.length} actions reached the tools, ${written.length} are written down`);
  });
  await check("a receipt is genuine and fits the records", async () => {
    const { json, status } = await person("/receipt/asking");
    must(json?.signature, `no receipt (${status})`);
    const key = createPublicKey({ key: Buffer.from(keys.receipts, "base64"), type: "spki", format: "der" });
    must(verify(null, Buffer.from(json.text), key, Buffer.from(json.signature, "hex")), "the signature is wrong");
    const records = await recordsOf("asking"), receipt = JSON.parse(json.text);
    must(receipt.count === records.length && receipt.last === records.at(-1).hash, "it speaks of other records");
  });
  return results;
}
