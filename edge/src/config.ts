import { createHash } from "node:crypto";
import type { Rule } from "./rules";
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
  const hash = key && sha256(key);
  const found = people.find(([, known]) => known === hash);
  if (!found) throw new Refusal(401, "unknown key");
  return found[0];
}
