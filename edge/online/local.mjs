// The online test's two programs on this computer, in Cloudflare's own simulator.
import { build } from "esbuild";
import { convertV4MiniflareOptions, Miniflare } from "miniflare";
import { gatewaySecrets, makeKeys, toolSecrets } from "./checks.mjs";

async function start(file, bindings, objects) {
  const bundle = await build({
    entryPoints: [new URL(file, import.meta.url).pathname], bundle: true, write: false, format: "esm", target: "es2023", external: ["cloudflare:*", "node:*"],
  });
  return new Miniflare(convertV4MiniflareOptions({
    host: "127.0.0.1", port: 0, modules: true, script: bundle.outputFiles[0].text, bindings,
    compatibilityDate: "2026-12-01", compatibilityFlags: ["nodejs_compat"],
    durableObjects: Object.fromEntries(Object.entries(objects).map(([name, className]) => [name, { className, useSQLite: true }])),
  }));
}

export async function onThisComputer(work) {
  const keys = makeKeys(), running = [], delay = 1;
  const address = async (one) => { running.push(one); return `http://127.0.0.1:${(await one.ready).port}`; };
  try {
    const tools = await address(await start("tools.ts", toolSecrets(keys), { LEDGER: "Ledger" }));
    const gateway = await address(await start("../src/index.ts", gatewaySecrets(keys, tools, delay), { RECORDS: "Records" }));
    return await work({ gateway, tools, keys, delay });
  } finally {
    await Promise.all(running.map((one) => one.dispose()));
  }
}
