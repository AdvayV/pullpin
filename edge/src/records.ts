import { DurableObject } from "cloudflare:workers";
import { type Env, sha256 } from "./config";
import { plain, refusal, type Rule, sameTool, visible } from "./rules";

/** `text` is what was hashed, exactly as stored. */
export interface Entry { number: number; time: number; kind: string; text: string; previous: string; hash: string }
/** `basedOn` is what a recheck found, for a person to read. `state` is the fingerprint of all of it. */
export interface Needs { approval: boolean; state: string; basedOn: string; delaySeconds: number }
export interface Waiting { waitsFor: "approval" | "delay"; ready: number; action: string; basedOn: string; text: string }
type Removal = { id: number; tool: string; rule: string; trialUntil: number; restoreAfter: number; refused: number };
export interface Action { server: string; tool: string; arguments: Record<string, unknown> }

/** The same action always gets the same name, whatever order its inputs come in. */
export const nameOf = (action: Action) => sha256(canonical(action));
/** For what a person stops: another spelling of the tool's name must not get around it. */
export const looseNameOf = (action: Action) => sha256(canonical({ ...action, tool: plain(action.tool) }));

/** One name for a tool, however it is spelled. */
const toolOf = ({ server, tool }: { server: string; tool: string }) => `${server}\n${plain(tool)}`;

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
      CREATE TABLE IF NOT EXISTS pending (action TEXT PRIMARY KEY, data TEXT, basedOn TEXT, about TEXT);
      CREATE TABLE IF NOT EXISTS approved (action TEXT PRIMARY KEY, until INTEGER, about TEXT, tool TEXT, extended INTEGER);
      CREATE TABLE IF NOT EXISTS waits (action TEXT PRIMARY KEY, data TEXT, ready INTEGER, stoppedBy TEXT);
      CREATE TABLE IF NOT EXISTS removals (id INTEGER PRIMARY KEY, server TEXT, tool TEXT, rule TEXT, trialUntil INTEGER, restoreAfter INTEGER, refused INTEGER);
      CREATE TABLE IF NOT EXISTS spent (day TEXT PRIMARY KEY, amount REAL);`);
  }

  write(kind: string, data: Record<string, unknown>): number {
    const last = this.sql.exec<{ number: number; hash: string }>("SELECT number, hash FROM entries ORDER BY number DESC LIMIT 1").toArray()[0];
    const entry = { number: (last?.number ?? 0) + 1, time: Date.now(), previous: last?.hash ?? "" };
    const text = JSON.stringify(data);
    const hash = sha256([entry.number, entry.time, kind, entry.previous, text].join("\n"));
    this.sql.exec("INSERT INTO entries VALUES (?, ?, ?, ?, ?, ?)", entry.number, entry.time, kind, text, entry.previous, hash);
    return entry.number;
  }

  /** Was this taken away while the gateway runs? Every removal counts, so a mild one can't replace a strict one. */
  refuse(action: Action): string | null {
    const taken = this.sql.exec<Removal>("SELECT * FROM removals WHERE server = ?", action.server).toArray().filter((one) => sameTool(one.tool, action.tool));
    for (const removal of taken) {
      const denied = refusal([JSON.parse(removal.rule) as Rule], action.server, action.tool, action.arguments);
      if (!denied) continue;
      this.write("refused", { ...action, reason: denied });
      const count = removal.refused + 1;
      this.sql.exec("UPDATE removals SET refused = ? WHERE id = ?", count, removal.id);
      // Only during the trial: later on, a hijacked agent could get a tool back just by asking for it.
      if (Date.now() < removal.trialUntil && count >= removal.restoreAfter) {
        this.sql.exec("DELETE FROM removals WHERE id = ?", removal.id); // only the one on trial, not what was taken away for good
        this.write("restored", { server: action.server, tool: removal.tool, by: "the trial" });
      }
      return denied;
    }
    return null;
  }

  /** Decide and write down in one step, so nothing can slip in between. Null means: go ahead. Without `goAhead`
   *  it only says whether anything stands in the way, and uses nothing up: that comes before the budget. */
  admit(action: Action, needs: Needs, goAhead: boolean): string | null {
    const about = nameOf(action), loose = looseNameOf(action), now = Date.now();
    // What a person approves is the action together with what it was based on when they looked at it.
    const name = needs.state ? sha256(about + needs.state) : about;
    const no = (kind: string, text: string) => { this.write(kind, { ...action, reason: text }); return text; };
    const denied = this.refuse(action);
    if (denied) return denied;

    // Once a person stopped something, waiting is not enough any more for this tool. Otherwise an agent could
    // change a detail, and wait until nobody is looking.
    const stops = this.stops(action.server, action.tool), same = stops.find((one) => one.action === loose);
    if (same) return no("refused", `This action was stopped by ${same.stoppedBy}.`);
    if (needs.approval || stops.length) {
      this.sql.exec("DELETE FROM approved WHERE until <= ?", now);
      if (!this.sql.exec("SELECT 1 FROM approved WHERE action = ?", name).toArray().length) {
        const outdated = this.sql.exec("DELETE FROM approved WHERE about = ? RETURNING action", about).toArray().length > 0;
        this.sql.exec("INSERT OR REPLACE INTO pending VALUES (?, ?, ?, ?)", name, visible(JSON.stringify(action)), needs.basedOn, about);
        this.trim("pending", "1");
        const why = outdated ? "Something changed since this was approved, so it needs approval again."
          : stops.length ? `${stops[0]!.stoppedBy} stopped something like this, so it needs approval first.` : "This action needs approval first.";
        return no("waiting", `${why} Someone must approve action ${name}, exactly as asked.`);
      }
    }

    if (needs.delaySeconds) {
      const wait = this.sql.exec<{ ready: number }>("SELECT ready FROM waits WHERE action = ?", loose).toArray()[0];
      if (!wait) {
        this.sql.exec("INSERT INTO waits VALUES (?, ?, ?, '')", loose, visible(JSON.stringify(action)), now + needs.delaySeconds * 1000);
        // Whatever is no longer shown to a person must wait again from the start. What a person stopped stays.
        this.trim("waits", "stoppedBy = ''");
        this.sql.exec("UPDATE approved SET until = until + ?, extended = 1 WHERE action = ? AND extended = 0", needs.delaySeconds * 1000, name); // waiting doesn't use up the time, but only once
      }
      if (!wait || wait.ready > now) return no("waiting", `This can't be undone, so it must wait ${needs.delaySeconds} seconds first. Ask again after that. Until then a person can stop action ${loose}.`);
    }

    if (!goAhead) return null;
    this.sql.exec("DELETE FROM waits WHERE action = ? AND stoppedBy = ''", loose);
    this.sql.exec("DELETE FROM approved WHERE action = ?", name); // an approval is good for one action
    this.write("asked", { ...action });
    return null;
  }

  /** Everything that waits for a person. As text, so that its size is known: see `trim`. */
  pending(): Waiting[] {
    return this.sql.exec<Waiting & Record<string, string>>(
      `SELECT 'approval' AS waitsFor, 0 AS ready, action, basedOn, data AS text FROM pending
       UNION ALL SELECT 'delay', ready, action, '', data FROM waits WHERE stoppedBy = ''`).toArray();
  }

  /** Keep only the newest, so that a person can always see all of them. What is dropped has to ask again. */
  private trim(table: "pending" | "waits", which: string): void {
    this.sql.exec(`DELETE FROM ${table} WHERE ${which} AND rowid NOT IN (SELECT id FROM (
      SELECT rowid AS id, row_number() OVER newest AS place, sum(length(data)) OVER newest AS size
      FROM ${table} WHERE ${which} WINDOW newest AS (ORDER BY rowid DESC)) WHERE place <= ? AND size <= ?)`, MOST_WAITING, MOST_TEXT);
  }

  /** What a person stopped with this tool, however its name is spelled. */
  private stops(server: string, tool: string): { action: string; stoppedBy: string }[] {
    return this.sql.exec<{ action: string; stoppedBy: string; data: string }>("SELECT action, stoppedBy, data FROM waits WHERE stoppedBy != ''").toArray()
      .filter(({ data }) => { const one = JSON.parse(data) as Action; return one.server === server && sameTool(one.tool, tool); });
  }

  approve(action: string, by: string, minutes: number): boolean {
    const known = this.sql.exec<{ about: string; data: string }>("DELETE FROM pending WHERE action = ? RETURNING about, data", action).toArray()[0];
    if (!known) return false;
    const what = JSON.parse(known.data) as Action;
    this.sql.exec("DELETE FROM waits WHERE action = ? AND stoppedBy = ''", looseNameOf(what)); // the delay starts after the approval
    this.sql.exec("INSERT OR REPLACE INTO approved VALUES (?, ?, ?, ?, 0)", action, Date.now() + minutes * 60_000, known.about, toolOf(what));
    this.write("approved", { action, by });
    return true;
  }

  veto(action: string, by: string): boolean {
    const known = this.sql.exec<{ data: string }>("UPDATE waits SET stoppedBy = ? WHERE action = ? RETURNING data", by, action).toArray()[0];
    if (!known) return false;
    this.sql.exec("DELETE FROM approved WHERE tool = ?", toolOf(JSON.parse(known.data) as Action)); // someone changed their mind about this tool
    this.write("stopped", { action, by });
    return true;
  }

  /** Take a tool away while the gateway runs. It can come back by itself only during the trial. */
  remove(rule: Rule, by: string, trialMinutes: number, restoreAfter: number): void {
    this.sql.exec("INSERT INTO removals (server, tool, rule, trialUntil, restoreAfter, refused) VALUES (?, ?, ?, ?, ?, 0)", rule.server, rule.tool, JSON.stringify(rule),
      Date.now() + trialMinutes * 60_000, restoreAfter);
    this.write("removed", { rule, by, trialMinutes, restoreAfter });
  }

  /** Give a tool back: end its removals, and forget what was stopped with it. */
  restore(server: string, tool: string, by: string): boolean {
    const mine = this.sql.exec<Removal>("SELECT * FROM removals WHERE server = ?", server).toArray().filter((one) => sameTool(one.tool, tool));
    const stops = this.stops(server, tool);
    for (const { id } of mine) this.sql.exec("DELETE FROM removals WHERE id = ?", id);
    for (const { action, data } of this.sql.exec<{ action: string; data: string }>("SELECT action, data FROM waits").toArray()) { // stopped or not: delays start again
      if (toolOf(JSON.parse(data) as Action) === toolOf({ server, tool })) this.sql.exec("DELETE FROM waits WHERE action = ?", action);
    }
    const known = mine.length + stops.length > 0;
    if (known) this.write("restored", { server, tool, by });
    return known;
  }

  /** A shared budget is kept in an object of its own, one per group. */
  spend(price: number, budget: number, day = new Date().toISOString().slice(0, 10)): string {
    const spent = this.sql.exec<{ amount: number }>("SELECT amount FROM spent WHERE day = ?", day).toArray()[0]?.amount ?? 0;
    if (price > 0 && spent + price > budget) return "";
    this.sql.exec("INSERT OR REPLACE INTO spent VALUES (?, ?)", day, spent + price);
    return day; // so that what is given back goes to the same day
  }

  /** The records after this number, as many as fit on one page, but at least one. */
  entries(after = 0): Entry[] {
    const page: Entry[] = [];
    let size = 0;
    for (const row of this.sql.exec<Omit<Entry, "text"> & { data: string }>("SELECT * FROM entries WHERE number > ? ORDER BY number", after)) {
      size += row.data.length * 2 + 500;
      if (page.length && size > PAGE) break;
      page.push({ number: row.number, time: row.time, kind: row.kind, text: row.data, previous: row.previous, hash: row.hash });
    }
    return page;
  }

  last(): { count: number; hash: string } {
    const last = this.sql.exec<{ number: number; hash: string }>("SELECT number, hash FROM entries ORDER BY number DESC LIMIT 1").toArray()[0];
    return { count: last?.number ?? 0, hash: last?.hash ?? "" };
  }
}

const MOST_WAITING = 100, MOST_TEXT = 1_000_000; // of each kind: how many, and how many characters together
const PAGE = 1_000_000; // characters: small enough for the 10 ms of computing that the free plan allows a request
