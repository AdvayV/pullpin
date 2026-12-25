// Runs the real Worker in Cloudflare's local simulator, with a pretend outside world.
import { createHash, generateKeyPairSync } from "node:crypto";
import { build } from "esbuild";
import { convertV4MiniflareOptions, Miniflare } from "miniflare";

export const REAL_KEY = "real-desk-key", STAND_IN = "stand-in-for-support", APPROVER = "asha-approves";
export const signer = generateKeyPairSync("ed25519");
export const sha = (text: string) => createHash("sha256").update(text).digest("hex");

export interface Seen { method: string; url: string; headers: Record<string, string>; body: any; raw: string }
type Answer = (seen: Seen) => { status?: number; headers?: Record<string, string>; body?: unknown; raw?: string };

const bundle = await build({
  entryPoints: [new URL("../src/index.ts", import.meta.url).pathname], bundle: true, write: false,
  format: "esm", target: "es2023", external: ["cloudflare:*", "node:*"],
});

export async function gateway(agent: object = {}, answer?: Answer, options: { records?: boolean; minutes?: number } = {}) {
  const seen: Seen[] = [];
  const config = {
    servers: {
      desk: { url: "https://desk.example/mcp", secret: "DESK_KEY" },
      other: { url: "https://other.example/mcp", secret: "DESK_KEY" },
      orders: { url: "https://orders.example/api", secret: "DESK_KEY", allow: ["GET /orders/", "POST /refunds"] },
    },
    agents: { support: { standIn: sha(STAND_IN), servers: ["desk", "orders"], ...agent } },
    approvers: { asha: sha(APPROVER) },
    approvalMinutes: options.minutes ?? 10,
  };
  const worker = new Miniflare(convertV4MiniflareOptions({
    modules: true, script: bundle.outputFiles[0]!.text, compatibilityDate: "2026-12-01", compatibilityFlags: ["nodejs_compat"],
    bindings: { CONFIG: JSON.stringify(config), DESK_KEY: REAL_KEY, SIGNING_KEY: signer.privateKey.export({ type: "pkcs8", format: "der" }).toString("base64") },
    ...(options.records === false ? {} : { durableObjects: { RECORDS: { className: "Records", useSQLite: true } } }),
    async outboundService(request: any) {
      const text = await request.text();
      const one: Seen = { method: request.method, url: request.url, headers: Object.fromEntries(request.headers), body: text ? JSON.parse(text) : null, raw: text };
      seen.push(one);
      const { status = 200, headers = {}, body, raw } = (answer ?? tools)(one);
      const { Response } = await import("miniflare");
      return new Response(raw ?? (body === undefined ? null : JSON.stringify(body)), { status, headers: { "content-type": "application/json", ...headers } }) as any;
    },
  }));
  const url = "https://gateway.example";
  const ask = async (path: string, body?: unknown, key: string | null = STAND_IN, method = body === undefined ? "GET" : "POST", more: Record<string, string> = {}) => {
    const response = await worker.dispatchFetch(url + path, {
      method, headers: { "content-type": "application/json", ...more, ...(key ? { authorization: `Bearer ${key}` } : {}) },
      ...(body === undefined ? {} : { body: typeof body === "string" ? body : JSON.stringify(body) }),
    });
    const text = await response.text();
    return { status: response.status, text, json: text ? JSON.parse(text) : null };
  };
  const call = (tool: string, input: object, id = 1) =>
    ask("/mcp/desk", { jsonrpc: "2.0", id, method: "tools/call", params: { name: tool, arguments: input } });
  const head = async (path: string, body: unknown) => Object.fromEntries((await worker.dispatchFetch(url + path, {
    method: "POST", headers: { "content-type": "application/json", authorization: `Bearer ${STAND_IN}` }, body: JSON.stringify(body) })).headers);
  const text = async (path: string) => (await worker.dispatchFetch(url + path, { headers: { authorization: `Bearer ${STAND_IN}` } })).text();
  return { ask, call, head, text, seen, stop: () => worker.dispose() };
}

/** A pretend tool server that repeats back what it was asked to do. */
export const tools: Answer = ({ body }) => {
  if (body?.method === "tools/list") return { body: { jsonrpc: "2.0", id: body.id, result: { tools: [{ name: "refund" }, { name: "read_order" }] } } };
  if (body?.id === undefined) return { status: 202 };
  const said = `did ${body.params?.name} ${JSON.stringify(body.params?.arguments ?? {})}`;
  return { body: { jsonrpc: "2.0", id: body.id, result: { content: [{ type: "text", text: said }], isError: false } } };
};
