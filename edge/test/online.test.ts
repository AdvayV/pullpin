// The online test (online/try.mjs) must be able to fail. That it takes everything down again is in takedown.test.ts.
import { readFileSync } from "node:fs";
import http from "node:http";
import { expect, test } from "vitest";
import { checks, makeKeys } from "../online/checks.mjs";
import { onThisComputer } from "../online/local.mjs";

test("every check passes with the gateway on this computer", async () => {
  const results = await onThisComputer(checks);
  expect(results.filter((one) => !one.ok)).toEqual([]);
  expect(results.length).toBeGreaterThan(12);
}, 60_000);

test("without a gateway in between, the checks notice", async () => {
  const results = await onThisComputer(async ({ tools, keys, delay }) => {
    const open = http.createServer(async (request, response) => { // passes everything on, and gives the real key to anyone
      const parts = []; for await (const part of request) parts.push(part);
      const path = request.url!.replace(/^\/mcp\/desk/, "/mcp").replace(/^\/http\/shop/, "/api");
      const answer = await fetch(tools + path, { method: request.method, headers: { authorization: `Bearer ${keys.real}`, "content-type": "application/json" },
        ...(parts.length ? { body: Buffer.concat(parts) } : {}) });
      response.writeHead(answer.status, { "content-type": "application/json" }).end(await answer.text());
    });
    await new Promise<void>((ready) => open.listen(0, "127.0.0.1", ready));
    try {
      return await checks({ gateway: `http://127.0.0.1:${(open.address() as any).port}`, tools, keys, delay });
    } finally { open.closeAllConnections(); open.close(); }
  });
  expect(results.filter((one) => one.ok).map((one) => one.name)).toEqual(["an ordinary conversation works"]);
}, 60_000);

test("each try has its own keys", () => {
  const [one, other] = [makeKeys(), makeKeys()];
  expect(one.real).not.toBe(other.real);
  expect(new Set([one.real, one.person, ...Object.values(one.agents)]).size).toBe(2 + Object.keys(one.agents).length);
});

test("the settings for Cloudflare hold what the simulator can't test", () => {
  for (const file of ["wrangler.toml", "online/tools.toml"]) {
    const settings = readFileSync(new URL(`../${file}`, import.meta.url), "utf8");
    expect(settings).toMatch(/^preview_urls = false$/m); // or each upload would get one more public address
    // Without this, a call to a server in the same account fails (error 1042), or goes around its protections.
    if (file === "wrangler.toml") expect(settings).toMatch(/^compatibility_flags = \[.*"global_fetch_strictly_public".*\]$/m);
  }
});
