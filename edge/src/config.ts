import { createHash } from "node:crypto";
import { type Rule, sameTool } from "./rules";
import type { Records } from "./records";

export interface Server {
  url: string;
  secret: string; // the name of the secret that holds the real key, never the key itself
  allow?: string[]; // for ordinary web APIs: "GET /orders/" allows everything below /orders/
}
export interface Agent {
  standIn: string; // SHA-256 of the key this agent was given
  servers: string[];
  rules?: Rule[];
  approval?: { server: string; tool: string; recheck?: { tool: string; inputs: string[] } }[];
  delay?: { server: string; tool: string; seconds: number }[]; // wait first, so a person can stop it
  group?: string; // agents in one group share a budget
  prices?: Record<string, number>; // what one use of a tool costs; unlisted tools are free
  budget?: number; // for the whole group, per day
}
export interface Config {
  servers: Record<string, Server>;
  agents: Record<string, Agent>;
  approvers: Record<string, string>; // name to SHA-256 of their key
  approvalMinutes: number;
}
export interface Env {
  CONFIG: string;
  RECORDS: DurableObjectNamespace<Records>;
  [secret: string]: unknown;
}

/** A reason to stop, shown to whoever asked. */
export class Refusal extends Error {
  constructor(readonly status: number, message: string) { super(message); }
}

export const sha256 = (text: string) => createHash("sha256").update(text).digest("hex");

/** Who holds this key? Only hashes are stored, so reading the settings gives nobody a key. */
export function holder(request: Request, people: [string, string][]): string {
  const key = /^Bearer (.+)$/.exec(request.headers.get("authorization") ?? "")?.[1];
  const hash = key ? sha256(key) : null;
  const found = people.find(([, known]) => hash !== null && known === hash); // no key must never equal no setting
  if (!found) throw new Refusal(401, "unknown key");
  return found[0];
}

/** Which settings each part must and may have. */
const SETTINGS: Record<string, { must: string[]; may?: string[] }> = {
  gateway: { must: ["servers", "agents", "approvers", "approvalMinutes"] },
  server: { must: ["url", "secret"], may: ["allow"] },
  agent: { must: ["standIn", "servers"], may: ["rules", "approval", "delay", "group", "prices", "budget"] },
  rule: { must: ["server", "tool", "how"], may: ["input", "most", "least", "only"] },
  approval: { must: ["server", "tool"], may: ["recheck"] },
  recheck: { must: ["tool", "inputs"] },
  delay: { must: ["server", "tool", "seconds"] },
};

/**
 * Read the settings, or stop. Ignoring a misspelled "approval" would leave a protection out
 * without a word, and that is exactly what this project looks for in other software.
 */
export function readConfig(text: string): Config {
  const config = JSON.parse(text) as Config;
  const wrong = (what: string): never => { throw new Error(`wrong settings: ${what}`); };
  const check = (kind: string, where: string, part: object) => {
    const { must, may = [] } = SETTINGS[kind]!, given = part && typeof part === "object" ? part as Record<string, unknown> : wrong(`${where} is empty`);
    for (const name of Object.keys(given)) if (![...must, ...may].includes(name)) wrong(`${where} has an unknown setting, ${name}`);
    for (const name of must) if (given[name] === undefined || given[name] === null) wrong(`${where} has no ${name}`);
  };
  const fingerprint = (where: string, value: unknown) => /^[0-9a-f]{64}$/.test(String(value)) || wrong(`${where} needs the SHA-256 of a key`);

  check("gateway", "the gateway", config);
  for (const [name, server] of Object.entries(config.servers)) check("server", name, server);
  for (const [name, { allow }] of Object.entries(config.servers)) { // "" or false would quietly make it a tool server, where nothing is on a list
    if (allow !== undefined && !(Array.isArray(allow) && allow.every((one) => typeof one === "string" && /^[A-Z]+ \//.test(one)))) wrong(`${name}'s allow must be a list such as ["GET /orders/"]`);
  }
  for (const [name, known] of Object.entries(config.approvers)) fingerprint(name, known);
  const budgets = new Map<string, number>();
  for (const { group, budget } of Object.values(config.agents)) {
    if (group === undefined || budget === undefined) continue;
    if ((budgets.get(group) ?? budget) !== budget) wrong(`the agents of group ${group} have different budgets, and the largest would count`);
    budgets.set(group, budget);
  }
  for (const [name, agent] of Object.entries(config.agents)) {
    check("agent", name, agent);
    fingerprint(name, agent.standIn);
    const parts = [...(agent.rules ?? []).map((rule) => ["rule", rule] as const), ...(agent.approval ?? []).map((one) => ["approval", one] as const),
      ...(agent.delay ?? []).map((one) => ["delay", one] as const)];
    for (const [kind, part] of parts) check(kind, `${name}'s ${kind}`, part);
    for (const server of [...agent.servers, ...parts.map(([, part]) => part.server)]) if (!Object.hasOwn(config.servers, server)) wrong(`${name} mentions an unknown server, ${server}`);
    // A web API has no tools: what it allows is in its own list. A rule for it would never be applied.
    for (const [kind, { server }] of parts) if (config.servers[server]!.allow) wrong(`${name} has a ${kind} for ${server}, which is a web API`);
    for (const kind of ["approval", "delay"] as const) { // only the first of two would count, and it might be the weaker one
      const list = agent[kind] ?? [];
      if (list.some((one, at) => list.findIndex((other) => other.server === one.server && sameTool(other.tool, one.tool)) !== at)) wrong(`${name} has two entries in ${kind} for one tool`);
    }
    for (const rule of agent.rules ?? []) checkRule(rule, wrong);
    for (const { recheck } of agent.approval ?? []) if (recheck) check("recheck", `${name}'s recheck`, recheck);
    for (const { seconds } of agent.delay ?? []) if (!(typeof seconds === "number" && seconds > 0)) wrong(`${name}'s delay needs a number of seconds`);
    const amount = (value: unknown) => typeof value === "number" && Number.isFinite(value) && value >= 0;
    if ((agent.prices || agent.budget !== undefined) && !amount(agent.budget)) wrong(`${name} needs a budget, a number of at least 0`);
    const priced = Object.entries(agent.prices ?? {});
    for (const [tool, price] of priced) {
      if (!amount(price)) wrong(`${name}'s price for ${tool} must be a number of at least 0`);
      if (priced.filter(([other]) => sameTool(other, tool)).length > 1) wrong(`${name} has two prices for ${tool}`);
    }
  }
  if (!(typeof config.approvalMinutes === "number" && config.approvalMinutes >= 0)) wrong("approvalMinutes must be a number");
  const keys = [...Object.values(config.agents).map(({ standIn }) => standIn), ...Object.values(config.approvers)];
  if (new Set(keys).size < keys.length) wrong("two of the agents and approvers share a key"); // an agent could approve itself
  return config;
}

/** Also used for rules that a person adds while the gateway runs. */
export function checkRule(rule: Rule, wrong: (what: string) => never): void {
  const odd = Object.keys(rule ?? {}).find((name) => ![...SETTINGS.rule!.must, ...SETTINGS.rule!.may!].includes(name));
  if (odd) wrong(`a rule has no setting called ${odd}`);
  const limit = rule as { input?: unknown; most?: unknown; least?: unknown; only?: unknown };
  const complete = rule?.how === "refused" || (rule?.how === "limited" && typeof limit.input === "string" && (limit.only === undefined ? Number.isFinite(limit.most) : limit.most === undefined && Array.isArray(limit.only)));
  if (!complete || typeof rule.server !== "string" || typeof rule.tool !== "string") wrong("a rule must refuse a tool, or limit one of its inputs with either most or only");
  if (limit.least !== undefined && (limit.most === undefined || !Number.isFinite(limit.least))) wrong("least must be a number, and goes with most");
  if (limit.most !== undefined && !((limit.least ?? 0) as number <= (limit.most as number))) wrong("a limit whose least is above its most allows nothing"); // least is 0 if it isn't given
}
