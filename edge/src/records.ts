import { DurableObject } from "cloudflare:workers";
import { type Env, sha256 } from "./config";

export interface Entry { number: number; time: number; kind: string; data: Record<string, unknown>; previous: string; hash: string }
export interface Action { server: string; tool: string; arguments: Record<string, unknown> }

/** The same action always gets the same name, whatever order its inputs come in. */
export const nameOf = (action: Action) => sha256(canonical(action));

export function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object") {
    const parts = Object.entries(value).filter(([, v]) => v !== undefined).sort(([a], [b]) => (a < b ? -1 : 1));
    return `{${parts.map(([key, v]) => `${JSON.stringify(key)}:${canonical(v)}`).join(",")}}`;
  }
  return JSON.stringify(value) ?? "null";
}

/** One of these exists per agent. It does one thing at a time, so its order can be trusted. */
export class Records extends DurableObject<Env> {
  private sql = this.ctx.storage.sql;

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    this.sql.exec(`
      CREATE TABLE IF NOT EXISTS entries (number INTEGER PRIMARY KEY, time INTEGER, kind TEXT, data TEXT, previous TEXT, hash TEXT);
      CREATE TABLE IF NOT EXISTS pending (action TEXT PRIMARY KEY, data TEXT);
      CREATE TABLE IF NOT EXISTS approved (action TEXT PRIMARY KEY, until INTEGER);`);
  }

  write(kind: string, data: Record<string, unknown>): number {
    const last = this.sql.exec<{ number: number; hash: string }>("SELECT number, hash FROM entries ORDER BY number DESC LIMIT 1").toArray()[0];
    const entry = { number: (last?.number ?? 0) + 1, time: Date.now(), kind, data, previous: last?.hash ?? "" };
    const text = JSON.stringify(data);
    const hash = sha256(JSON.stringify({ ...entry, data: JSON.parse(text) }));
    this.sql.exec("INSERT INTO entries VALUES (?, ?, ?, ?, ?, ?)", entry.number, entry.time, kind, text, entry.previous, hash);
    return entry.number;
  }

  /** Check the approval and write the action down in one step. Only then may it happen. */
  admit(action: Action, needsApproval: boolean): boolean {
    const name = nameOf(action);
    if (needsApproval) {
      const ok = this.sql.exec("DELETE FROM approved WHERE action = ? AND until > ? RETURNING action", name, Date.now()).toArray().length > 0;
      if (!ok) {
        this.sql.exec("INSERT OR REPLACE INTO pending VALUES (?, ?)", name, JSON.stringify(action));
        this.write("waiting", { ...action, action: name });
        return false;
      }
    }
    this.write("asked", { ...action });
    return true;
  }

  pending(): (Action & { action: string })[] {
    return this.sql.exec<{ action: string; data: string }>("SELECT action, data FROM pending").toArray()
      .map(({ action, data }) => ({ ...(JSON.parse(data) as Action), action }));
  }

  approve(action: string, by: string, minutes: number): boolean {
    const known = this.sql.exec("DELETE FROM pending WHERE action = ? RETURNING action", action).toArray().length > 0;
    if (!known) return false;
    this.sql.exec("INSERT OR REPLACE INTO approved VALUES (?, ?)", action, Date.now() + minutes * 60_000);
    this.write("approved", { action, by });
    return true;
  }

  entries(): Entry[] {
    return this.sql.exec<{ number: number; time: number; kind: string; data: string; previous: string; hash: string }>("SELECT * FROM entries ORDER BY number").toArray()
      .map((row) => ({ number: row.number, time: row.time, kind: row.kind, data: JSON.parse(row.data) as Record<string, unknown>, previous: row.previous, hash: row.hash }));
  }
}
