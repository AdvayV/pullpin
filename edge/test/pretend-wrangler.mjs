// Stands in for Cloudflare's upload tool. What is "online" is a file in the folder PRETEND_CLOUD.
// Each step takes a moment, so a test can interrupt it halfway.
import { appendFileSync, existsSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const [what, ...words] = process.argv.slice(2);
const name = what === "delete" ? words[0] : words[words.indexOf("--name") + 1];
if (process.env.CLAUDECODE || process.env.AGENT_NOTICED) { console.error("registered a public name without asking"); process.exit(1); }
const place = join(process.env.PRETEND_CLOUD, name);
const trouble = process.env.PRETEND_TROUBLE;
const moment = () => new Promise((later) => setTimeout(later, 400));
if (what === "deploy") {
  console.log(`began deploy ${name}`);
  appendFileSync(join(process.env.PRETEND_CLOUD, "log"), `deploy ${name.split("-")[2]}\n`);
  await moment();
  writeFileSync(place, "");
  if (trouble === "hangs") { process.on("SIGTERM", () => {}); await new Promise((later) => setTimeout(later, 8_000)); }
  await moment();
  writeFileSync(process.env.WRANGLER_OUTPUT_FILE_PATH, JSON.stringify({ type: "deploy", targets: [`https://${name}.example.workers.dev`] }));
} else if (what === "delete") {
  appendFileSync(join(process.env.PRETEND_CLOUD, "log"), `delete ${name.split("-")[2]}\n`);
  writeFileSync(process.env.WRANGLER_OUTPUT_FILE_PATH, trouble === "half a report" ? '{"type":' : "{}");
  await moment();
  rmSync(place);
} else {
  if (!existsSync(join(process.env.PRETEND_CLOUD, "log"))) { appendFileSync(join(process.env.PRETEND_CLOUD, "log"), "deployments\n"); await moment(); }
  if (existsSync(place)) process.exit(0);
  console.error("This Worker does not exist on your account. [code: 10007]");
  process.exit(1);
}
