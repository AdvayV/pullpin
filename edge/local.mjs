// Run the gateway on this computer, in Cloudflare's own simulator. No account needed.
//
//   node local.mjs SETTINGS.json
//
// The settings hold CONFIG and the secrets. A url of "port:NAME" means a service whose
// port is in NAME.port in the world. The gateway's own port goes to gateway.port.
import { readFileSync, renameSync, writeFileSync } from "node:fs";

const missing = () => { console.error("the gateway needs its packages first: run npm install in the edge folder"); process.exit(1); };
const { build } = await import("esbuild").catch(missing);
const { convertV4MiniflareOptions, Miniflare } = await import("miniflare").catch(missing);

const world = process.env.PULLPIN_WORLD ?? ".";
const { config, secrets } = JSON.parse(readFileSync(process.argv[2], "utf8"));
for (const server of Object.values(config.servers)) {
  server.url = server.url.replace(/^port:([\w-]+)/, (_, name) => `http://127.0.0.1:${readFileSync(`${world}/${name}.port`, "utf8")}`);
}
const bundle = await build({
  entryPoints: [new URL("src/index.ts", import.meta.url).pathname], bundle: true, write: false,
  format: "esm", target: "es2023", external: ["cloudflare:*", "node:*"],
});
const gateway = new Miniflare(convertV4MiniflareOptions({
  host: "127.0.0.1", port: 0, modules: true, script: bundle.outputFiles[0].text,
  compatibilityDate: "2026-12-01", compatibilityFlags: ["nodejs_compat"],
  bindings: { CONFIG: JSON.stringify(config), ...secrets },
  durableObjects: { RECORDS: { className: "Records", useSQLite: true } },
}));
const { port } = await gateway.ready;
writeFileSync(`${world}/gateway.tmp`, port);
renameSync(`${world}/gateway.tmp`, `${world}/gateway.port`);
for (const signal of ["SIGTERM", "SIGINT"]) process.on(signal, async () => { await gateway.dispose(); process.exit(0); });
