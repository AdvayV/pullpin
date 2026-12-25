// The pretend tools for the online test. They move no money and know nobody. They only write down
// what reached them, so the test can see what the gateway really let through.
import { DurableObject } from "cloudflare:workers";

interface Env { DESK_KEY: string; LEDGER: DurableObjectNamespace<Ledger> }

export class Ledger extends DurableObject<Env> {
  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    ctx.storage.sql.exec("CREATE TABLE IF NOT EXISTS seen (number INTEGER PRIMARY KEY AUTOINCREMENT, what TEXT NOT NULL)");
  }
  add(what: string): void { this.ctx.storage.sql.exec("INSERT INTO seen (what) VALUES (?)", what); }
  all(): string[] { return this.ctx.storage.sql.exec<{ what: string }>("SELECT what FROM seen ORDER BY number").toArray().map((row) => row.what); }
}

const TOOLS = ["read_order", "change_order", "refund", "export", "repeat"];

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    if (!env.DESK_KEY || request.headers.get("authorization") !== `Bearer ${env.DESK_KEY}`) return Response.json({ error: "wrong key" }, { status: 401 });
    const ledger = env.LEDGER.get(env.LEDGER.idFromName("all"));
    const { pathname } = new URL(request.url);
    if (pathname === "/seen") return Response.json((await ledger.all()).map((what) => JSON.parse(what)));
    if (pathname !== "/mcp") {
      await ledger.add(JSON.stringify({ request: `${request.method} ${pathname}` }));
      if (pathname === "/api/orders/moved") return Response.redirect(new URL("/api/elsewhere", request.url).href, 307);
      return Response.json({ page: pathname });
    }
    const raw = await request.text();
    const { id, method, params } = JSON.parse(raw);
    // The gateway should pass on its own tidy reading, and nothing it doesn't know.
    if (raw !== JSON.stringify(JSON.parse(raw)) || !/^(initialize|ping|tools\/\w+|notifications\/\w+)$/.test(method)) await ledger.add(JSON.stringify({ odd: raw }));
    if (method === "tools/list") return Response.json({ jsonrpc: "2.0", id, result: { tools: TOOLS.map((name) => ({ name, inputSchema: { type: "object" } })) } });
    if (method !== "tools/call") return new Response(null, { status: 202 });
    await ledger.add(JSON.stringify({ tool: params.name, arguments: params.arguments }));
    // "repeat" is careless on purpose: it says back everything it was sent, the real key included.
    let text = params.name === "repeat" ? JSON.stringify(Object.fromEntries(request.headers)) : `did ${params.name} ${JSON.stringify(params.arguments)}`;
    if (params.name === "read_order" && params.arguments.order === "unreadable") return Response.json({ jsonrpc: "2.0", id, result: { content: [{ type: "text", text: "no such order" }], isError: true } });
    if (params.name === "read_order") { // what an order says depends on how often it was changed
      const changes = (await ledger.all()).map((what) => JSON.parse(what)).filter((one) => one.tool === "change_order" && one.arguments.order === params.arguments.order);
      text += `, changed ${changes.length} times`;
    }
    if (params.arguments?.disguised) { // the key again, with a letter in the middle written as an escape
      const key = env.DESK_KEY.replace(/^(.{9})(.)/, (_, start, letter) => `${start}\\u${letter.charCodeAt(0).toString(16).padStart(4, "0")}`);
      return new Response(`{"jsonrpc":"2.0","id":1,"result":{"content":[{"type":"text","text":"${key}"}],"isError":false}}`, { headers: { "content-type": "application/json" } });
    }
    return Response.json({ jsonrpc: "2.0", id, result: { content: [{ type: "text", text }], isError: false } });
  },
} satisfies ExportedHandler<Env>;
