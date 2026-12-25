// Pullpin Edge: a gateway between agents and the things they use.
//
//   POST /mcp/SERVER          an agent talks to a tool server
//   ANY  /http/SERVER/...     an agent uses an ordinary web API
//   GET  /pending             a person sees which actions wait for approval
//   POST /approve             a person approves one exact action, once
//   POST /veto                a person stops an action that is waiting out its delay
//   POST /remove, /restore    a person takes a tool away, or gives it back
//   GET  /records/AGENT       a person reads everything an agent did, page by page
//   GET  /receipt/AGENT       a signed note of how many records there are and what the last one is

import { type Agent, checkRule, type Config, type Env, holder, readConfig, Refusal, type Server, sha256 } from "./config";
import { type Action, type Entry, type Needs, Records, type Waiting } from "./records";
import { hidesSomething, namedTwice, refusal, type Rule, sameTool, visible } from "./rules";

export { Records };

const SHOWN = 2000; // characters of what an action is based on, for a person to read
const LARGEST = 100_000; // characters in one message: small enough to write every action down whole
const UNDERSTOOD = /^(initialize|ping|tools\/list|tools\/call|notifications\/[a-z_/]+)$/;

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    try {
      return await route(request, env, readConfig(env.CONFIG));
    } catch (problem) {
      if (problem instanceof Refusal) return Response.json({ error: problem.message }, { status: problem.status });
      console.error(problem);
      return Response.json({ error: "the gateway had a problem, so nothing was passed on" }, { status: 500 });
    }
  },
} satisfies ExportedHandler<Env>;

async function route(request: Request, env: Env, config: Config): Promise<Response> {
  const { pathname, search } = new URL(request.url);
  const [, area, name = ""] = pathname.split("/");

  if (area === "mcp" || area === "http") {
    const who = holder(request, Object.entries(config.agents).map(([agent, { standIn }]) => [agent, standIn]));
    const agent = config.agents[who]!, server = config.servers[name];
    if (!server) throw new Refusal(404, "no such server");
    if (!agent.servers.includes(name)) throw new Refusal(403, "this agent has no access to this server");
    const visit: Visit = { env, who, agent, name, server };
    // Each kind of server has one entrance. Through the other one, its rules would not be applied.
    if ((area === "http") !== !!server.allow) throw new Refusal(404, area === "http" ? "this server is not a web API" : "this server is a web API, not a tool server");
    if (area === "http") return webApi(request, visit, pathname.slice(`/http/${name}`.length), search);
    for (const header of ["mcp-session-id", "mcp-protocol-version"]) short(header, request.headers.get(header) ?? "");
    if (request.method !== "POST") throw new Refusal(405, "send messages with POST");
    return mcp(request, visit);
  }

  const by = holder(request, Object.entries(config.approvers)); // everything else is for people
  if (area === "records" && Object.hasOwn(config.agents, name)) return somePage(env, name, new URL(request.url).searchParams.get("after"));
  if (area === "receipt" && Object.hasOwn(config.agents, name)) return Response.json(await receipt(env, name));
  if (area === "pending") return allWaiting(env, Object.keys(config.agents));
  if (request.method === "POST" && Object.hasOwn(ORDERS, area ?? "")) {
    const order = (await request.json().catch(() => null)) as Order | null;
    if (!order || typeof order !== "object") throw new Refusal(400, "send what to do as JSON");
    const odd = Object.keys(order).find((name) => !ORDERS[area!]!.includes(name));
    if (odd) throw new Refusal(400, `${area} has no setting called ${odd}`);
    if (!Object.hasOwn(config.agents, order.agent)) throw new Refusal(404, "no such agent");
    const records = recordsOf(env, order.agent);
    if (area === "approve" && !(await records.approve(order.action, by, config.approvalMinutes))) throw new Refusal(404, "nobody asked for this action");
    if (area === "veto" && !(await records.veto(order.action, by))) throw new Refusal(404, "no such action is waiting");
    if (area === "remove") checkRule(order.rule, (what) => { throw new Refusal(400, what); });
    if (area === "remove" && (!Object.hasOwn(config.servers, order.rule.server) || config.servers[order.rule.server]!.allow)) throw new Refusal(404, "no such tool server");
    if (area === "remove") {
      const { trialMinutes = 0, restoreAfter = 0 } = order;
      if (!(typeof trialMinutes === "number" && trialMinutes >= 0)) throw new Refusal(400, "trialMinutes must be a number");
      if (trialMinutes && !(Number.isInteger(restoreAfter) && restoreAfter > 0)) throw new Refusal(400, "a trial needs restoreAfter: after how many refusals the tool comes back");
      await records.remove(order.rule, by, trialMinutes, restoreAfter);
    }
    if (area === "restore" && !(await records.restore(order.server, order.tool, by))) throw new Refusal(404, "nothing was taken away there");
    return Response.json({ done: area, by });
  }
  throw new Refusal(404, "no such page");
}

/** What a person can tell the gateway to do, and what each order may say. */
const ORDERS: Record<string, string[]> = {
  approve: ["agent", "action"], veto: ["agent", "action"], remove: ["agent", "rule", "trialMinutes", "restoreAfter"], restore: ["agent", "server", "tool"],
};
interface Order { agent: string; action: string; rule: Rule; server: string; tool: string; trialMinutes?: number; restoreAfter?: number }

/** One agent after the other. If one can't be read, that is on the list too: it must not hide the others, or itself. */
function allWaiting(env: Env, agents: string[]): Response {
  async function* parts() {
    for (const agent of agents) {
      try {
        for (const { text, ...rest } of await recordsOf(env, agent).pending()) { // `text` is stored the visible way
          const about = visible(JSON.stringify(rest)).slice(1, -1);
          const warning = hidesSomething(about) || hidesSomething(text) ? { warning: "This holds characters that can't be seen, or that turn the text around. Read the raw answer." } : {};
          yield `${JSON.stringify({ agent, ...warning }).slice(0, -1)},${about},${text.slice(1)}`;
        }
      } catch (problem) {
        console.error(problem);
        yield JSON.stringify({ agent, problem: "what this agent waits for can't be read right now" });
      }
    }
  }
  return streamed(parts());
}

/** A list that is passed on piece by piece, so it never has to fit in memory. */
function streamed(parts: AsyncGenerator<string>): Response {
  const write = new TextEncoder();
  let first = true;
  return new Response(new ReadableStream({
    async pull(out) {
      const { value, done } = await parts.next();
      out.enqueue(write.encode(done ? (first ? "[]" : "]") : (first ? "[" : ",") + value));
      first = false;
      if (done) out.close();
    },
  }), { headers: { "content-type": "application/json" } });
}

/** One page of records. If there are more, the last item says where: a list that just ended would look complete. */
async function somePage(env: Env, agent: string, after: string | null): Promise<Response> {
  if (!/^\d{1,15}$/.test(after ?? "0")) throw new Refusal(400, "after must be the number of a record");
  const page = await recordsOf(env, agent).entries(Number(after ?? 0)), { count } = await recordsOf(env, agent).last();
  // `data` is the same as `text`, easier to read. It is JSON already: taking it apart would cost time we may not have.
  const parts = page.map((entry) => `${JSON.stringify(entry).slice(0, -1)},"data":${entry.text}}`);
  const end = page.at(-1)?.number ?? count;
  if (end < count) parts.push(JSON.stringify({ more: `/records/${agent}?after=${end}` }));
  return new Response(`[${parts.join(",")}]`, { headers: { "content-type": "application/json" } });
}

/** Keep receipts somewhere else. Then nobody can rewrite the records, not even whoever runs this. */
async function receipt(env: Env, agent: string): Promise<{ text: string; signature: string }> {
  if (typeof env.SIGNING_KEY !== "string") throw new Refusal(501, "this gateway has no signing key");
  const { count, hash } = await recordsOf(env, agent).last();
  const text = JSON.stringify({ agent, count, last: hash, time: Date.now() });
  const raw = Uint8Array.from(atob(env.SIGNING_KEY), (letter) => letter.charCodeAt(0));
  const key = await crypto.subtle.importKey("pkcs8", raw, { name: "Ed25519" }, false, ["sign"]);
  const signature = new Uint8Array(await crypto.subtle.sign("Ed25519", key, new TextEncoder().encode(text)));
  return { text, signature: [...signature].map((byte) => byte.toString(16).padStart(2, "0")).join("") };
}

interface Visit { env: Env; who: string; agent: Agent; name: string; server: Server }

/** What the gateway may ask of an agent's records, from outside the object that keeps them. */
interface RecordKeeper {
  write(kind: string, data: Record<string, unknown>): Promise<number>;
  refuse(action: Action): Promise<string | null>;
  admit(action: Action, needs: Needs, goAhead: boolean): Promise<string | null>;
  approve(action: string, by: string, minutes: number): Promise<boolean>;
  veto(action: string, by: string): Promise<boolean>;
  remove(rule: Rule, by: string, trialMinutes: number, restoreAfter: number): Promise<void>;
  restore(server: string, tool: string, by: string): Promise<boolean>;
  spend(price: number, budget: number, day?: string): Promise<string>;
  pending(): Promise<Waiting[]>;
  entries(after: number): Promise<Entry[]>;
  last(): Promise<{ count: number; hash: string }>;
}
const recordsOf = (env: Env, agent: string) => env.RECORDS.get(env.RECORDS.idFromName(agent)) as unknown as RecordKeeper;

/** No record, no key: if an action can't be written down, it doesn't happen. */
async function writtenDown<T>(write: () => Promise<T>): Promise<T> {
  try {
    return await write();
  } catch {
    throw new Refusal(503, "this can't be written down right now, so it wasn't done");
  }
}

/** The action has already happened, and "asked" is on record. A missing answer shows as a gap. */
async function note(visit: Visit, data: Record<string, unknown>): Promise<void> {
  try {
    await recordsOf(visit.env, visit.who).write("answered", data);
  } catch (problem) {
    console.error("could not record an answer", problem);
  }
}

// --- tool servers -----------------------------------------------------------------

async function mcp(request: Request, visit: Visit): Promise<Response> {
  const { env, who, agent, name } = visit;
  const text = await request.text();
  if (text.length > LARGEST) throw new Refusal(413, "message too large");
  let message: any;
  let rounded = false; // reading turns 9007199254740993 into ...992, which may be someone else's order
  try {
    message = JSON.parse(text, (_, value, read?: { source?: string }) => { rounded ||= typeof value === "number" && !isExactly(read?.source ?? "", value); return value; });
  } catch { return rpcError(null, -32700, "Parse error"); }
  if (rounded) return rpcError(null, -32600, "Invalid request: it holds a number that can't be passed on exactly. Send it as text.");
  if (!message || typeof message !== "object" || Array.isArray(message) || message.jsonrpc !== "2.0" || typeof message.method !== "string") {
    return rpcError(null, -32600, "Invalid request");
  }
  const { id } = message; // it goes along without being judged or recorded, so it can't be anything large
  if (!(id === undefined || id === null || Number.isInteger(id) || (typeof id === "string" && id.length <= 100))) {
    return rpcError(null, -32600, "Invalid request: the id must be a whole number or a short text");
  }
  if (!UNDERSTOOD.test(message.method)) return rpcError(message.id ?? null, -32601, `Method not found: ${message.method}`);
  // From here on we judge and pass on our own reading, so the server can't see something else.
  // Writing it out could change a value, so we read it once more, and only keep what we know.
  let reading = JSON.stringify({ jsonrpc: "2.0", id: message.id, method: message.method, params: message.params });
  message = JSON.parse(reading);
  if (message.method !== "tools/call") return reply(await pass(visit, "POST", visit.server.url, reading, request, message.id));

  const tool = message.params?.name, input = message.params?.arguments ?? {};
  if (typeof tool !== "string" || typeof input !== "object" || Array.isArray(input)) return rpcError(message.id ?? null, -32602, "Invalid tool call");
  if (namedTwice(input)) return rpcError(message.id ?? null, -32602, "Invalid tool call: it names one input in two spellings");
  const action: Action = { server: name, tool, arguments: input };
  reading = JSON.stringify({ jsonrpc: "2.0", id: message.id, method: message.method, params: { name: tool, arguments: input } }); // nothing that isn't judged and recorded

  const denied = refusal(agent.rules ?? [], name, tool, input);
  if (denied) {
    await writtenDown(() => recordsOf(env, who).write("refused", { ...action, reason: denied }));
    return toolError(message.id, denied);
  }
  const mine = <T extends { server: string; tool: string }>(list: T[] = []) => list.find((one) => one.server === name && sameTool(one.tool, tool));
  const gone = await writtenDown(() => recordsOf(env, who).refuse(action));
  if (gone) return toolError(message.id, gone);
  const approval = mine(agent.approval);
  const found = approval?.recheck ? await look(visit, request, approval.recheck, input) : { state: "", basedOn: "" };
  if (!found) {
    const why = "What this action is based on can't be checked right now, so it wasn't done.";
    await writtenDown(() => recordsOf(env, who).write("refused", { ...action, reason: why }));
    return toolError(message.id, why);
  }
  const needs = { approval: !!approval, ...found, delaySeconds: mine(agent.delay)?.seconds ?? 0 };
  const waiting = await writtenDown(() => recordsOf(env, who).admit(action, needs, false));
  if (waiting) return toolError(message.id, waiting);
  const price = Object.entries(agent.prices ?? {}).find(([priced]) => sameTool(priced, tool))?.[1] ?? 0;
  const purse = price ? recordsOf(env, `group ${agent.group ?? who}`) : null;
  const day = purse ? await writtenDown(() => purse.spend(price, agent.budget ?? 0)) : "";
  if (purse && !day) {
    const why = `This would go over the budget: ${tool} costs ${price}.`;
    await writtenDown(() => recordsOf(env, who).write("over budget", { ...action, reason: why }));
    return toolError(message.id, why);
  }
  const no = await writtenDown(() => recordsOf(env, who).admit(action, needs, true)); // asked again: it may have been used up meanwhile
  if (no) {
    if (purse) await purse.spend(-price, 0, day); // it didn't happen, so it costs nothing
    return toolError(message.id, no);
  }

  const answer = await passAndNote(visit, { ...action }, () => pass(visit, "POST", visit.server.url, reading, request, message.id));
  await note(visit, { ...action, ...whatHappened(answer) });
  return reply(answer);
}

/** Only a proper result counts as done. Anything unclear is "unknown", never "done". */
function whatHappened({ status, text }: Answer): { outcome: "done" | "failed" | "unknown"; said: string } {
  let answer: any = null;
  try { answer = JSON.parse(text); } catch { /* not an answer we understand */ }
  const result = answer?.method === undefined ? answer?.result : undefined;
  const content = Array.isArray(result?.content) ? result.content : [];
  const said = content.map((part: any) => (typeof part?.text === "string" ? part.text : "")).join("\n").slice(0, 2000);
  if (answer?.error || result?.isError === true) return { outcome: "failed", said };
  const clear = status >= 200 && status < 300 && result && typeof result === "object" && !Array.isArray(result);
  return { outcome: clear ? "done" : "unknown", said };
}

/** Once a request is on its way, a broken answer doesn't mean that nothing happened. */
async function passAndNote(visit: Visit, data: Record<string, unknown>, send: () => Promise<Answer>): Promise<Answer> {
  try {
    return await send();
  } catch (problem) {
    const said = problem instanceof Refusal ? problem.message : "no answer came back";
    await note(visit, { ...data, outcome: "unknown", said });
    throw problem instanceof Refusal ? problem : new Refusal(502, "no proper answer came back, so nobody knows whether it was done");
  }
}

/** What an action is based on, such as the order behind a refund: its fingerprint, and the text for a person.
 *  Null if the server gave no proper answer: two identical errors must not count as "nothing changed". */
async function look(visit: Visit, request: Request, how: { tool: string; inputs: string[] }, input: Record<string, unknown>): Promise<{ state: string; basedOn: string } | null> {
  const params = { name: how.tool, arguments: Object.fromEntries(how.inputs.map((one) => [one, input[one]])) };
  await writtenDown(() => recordsOf(visit.env, visit.who).write("rechecked", { server: visit.name, tool: how.tool, arguments: params.arguments }));
  const { text } = await pass(visit, "POST", visit.server.url, JSON.stringify({ jsonrpc: "2.0", id: "recheck", method: "tools/call", params }), request, "recheck");
  try {
    const { result } = JSON.parse(text);
    if (!result || result.isError) return null;
    const basedOn = JSON.stringify(result);
    return { state: sha256(text), basedOn: basedOn.length > SHOWN ? `${basedOn.slice(0, SHOWN)} ... (cut off here)` : basedOn };
  } catch {
    return null;
  }
}

const rpcError = (id: unknown, code: number, message: string) => Response.json({ jsonrpc: "2.0", id, error: { code, message } });
const toolError = (id: unknown, text: string) =>
  Response.json({ jsonrpc: "2.0", id, result: { content: [{ type: "text", text }], isError: true } });

// --- ordinary web APIs --------------------------------------------------------------

async function webApi(request: Request, visit: Visit, path: string, search: string): Promise<Response> {
  const { env, who, name, server } = visit;
  // Written in a disguise, such as %2e%2e for "..", a path could mean something else to the server.
  const plain = !/%2e|%2f|%5c|%25|;|\\|\/\//i.test(path);
  const allowed = plain && (server.allow ?? []).some((rule) => {
    const [method, place = ""] = rule.split(" ");
    return method === request.method && (place.endsWith("/") ? path.startsWith(place) : path === place);
  });
  const asked = `${request.method} ${path}${search}`;
  if (!allowed) {
    await writtenDown(() => recordsOf(env, who).write("refused", { server: name, request: asked }));
    throw new Refusal(403, "this request isn't on the list");
  }
  contentType(request); // before anything is written down
  const body = request.method === "GET" || request.method === "HEAD" ? null : await request.text();
  if (body && body.length > LARGEST) throw new Refusal(413, "message too large");
  await writtenDown(() => recordsOf(env, who).write("asked", { server: name, request: asked, ...(body ? { body } : {}) }));
  const answer = await passAndNote(visit, { server: name, request: asked }, () => pass(visit, request.method, server.url + path + search, body, request));
  await note(visit, { server: name, request: asked, status: answer.status });
  return reply(answer);
}

// --- passing things on -----------------------------------------------------------------

interface Answer { status: number; text: string; type: string; session: string | null }

async function pass(visit: Visit, method: string, url: string, body: string | null, from: Request, id?: unknown): Promise<Answer> {
  const key = visit.env[visit.server.secret];
  if (typeof key !== "string" || !key) throw new Refusal(500, "the gateway has no key for this server");
  const headers = new Headers({ authorization: `Bearer ${key}`, accept: "application/json, text/event-stream", "user-agent": "pullpin-edge" });
  const type = visit.server.allow ? contentType(from) : "application/json"; // for tools: what we wrote, whatever the agent called it
  if (type) headers.set("content-type", type);
  for (const header of ["mcp-session-id", "mcp-protocol-version"]) { // nothing else goes along
    const value = from.headers.get(header);
    if (value) headers.set(header, short(header, value));
  }
  const response = await fetch(url, { method, headers, body, redirect: "manual" });
  if (response.status >= 300 && response.status < 400) throw new Refusal(502, "the server tried to send us elsewhere, so the key stayed here");

  let text = withoutKey(await response.text(), key); // a server may repeat what it was sent
  let kind = response.headers.get("content-type") ?? "application/json";
  if (kind.startsWith("text/event-stream")) {
    text = withoutKey(fromStream(text, id), key);
    kind = "application/json";
  }
  const session = response.headers.get("mcp-session-id");
  if (session?.includes(key)) throw new Refusal(502, "the server's answer held the real key, so it stays here");
  return { status: response.status, text, type: kind.includes(key) ? "application/octet-stream" : kind, session };
}

/** These go along without being judged, so they must not be able to carry much. */
function short(header: string, value: string): string {
  if (value.length > 200) throw new Refusal(400, `${header} is too long`);
  return value;
}

/** We read every body as UTF-8. A server that is told otherwise could read something in it that we didn't judge. */
function contentType(request: Request): string | null {
  const type = request.headers.get("content-type");
  if (type) short("content-type", type);
  for (const [, rest] of (type ?? "").matchAll(/charset([^;]*)/gi)) {
    if (!/^\s*=\s*("?)utf-?8\1\s*$/i.test(rest!)) throw new Refusal(415, "send text as UTF-8");
  }
  return type;
}

/** Take the key out. If it is still there once every escape such as \\u0072 is undone, keep the whole answer
 *  here. This is for servers that repeat what they were sent: one that wants to give the key away always can. */
function withoutKey(text: string, key: string): string {
  const cleaned = text.replaceAll(key, "[key removed]");
  const plain = unescaped(cleaned);
  if (plain === null || plain.includes(unescaped(key) ?? key)) throw new Refusal(502, "the server's answer held the real key in disguise, so it stays here");
  return cleaned;
}

/** Also undoes escapes of escapes, as in JSON inside a text inside JSON. Null if there is no end to them. */
function unescaped(text: string): string | null {
  for (let layer = 0; layer < 10; layer++) {
    const before = text;
    text = text.replace(/(?<!\\)\\+(?:u([0-9a-f]{4})|(["/]))/gi, (_, code, sign) => (code ? String.fromCharCode(parseInt(code, 16)) : sign));
    if (text === before) return text;
  }
  return null;
}

/** Is this the same number as the text it was read from? 1.50 and 15e-1 are; a long order number may be rounded. */
function isExactly(source: string, value: number): boolean {
  const digits = (text: string) => {
    const [, sign, whole = "", part = "", power = "0"] = /^(-?)(\d+)(?:\.(\d+))?(?:e([+-]?\d+))?$/i.exec(text) ?? [];
    const all = (whole + part).replace(/^0+/, ""), short = all.replace(/0+$/, "");
    return short && `${sign}${short}e${Number(power) - part.length + all.length - short.length}`;
  };
  return Number.isFinite(value) && source.length < 400 && digits(source) === digits(String(value));
}

/** Tool servers may answer as a stream of events. Pick out the one that answers our message. */
function fromStream(stream: string, id: unknown): string {
  for (const event of stream.split(/\r?\n\r?\n/)) {
    const data = event.split(/\r?\n/).filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart()).join("\n");
    try {
      const message = JSON.parse(data);
      if (message.id === id && message.method === undefined) return data; // the server may ask something itself, with the same number
    } catch { /* not a message: look further */ }
  }
  throw new Refusal(502, "the server's answer could not be understood");
}

function reply({ status, text, type, session }: Answer): Response {
  const headers = new Headers({ "content-type": type });
  if (session) headers.set("mcp-session-id", session);
  return new Response(status === 204 || status === 202 ? null : text, { status, headers });
}
