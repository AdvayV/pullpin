// Puts the gateway and the pretend tools on Cloudflare, runs the checks and takes both down again.
// Their names are new each time, so nothing else in the account is ever touched.
import { spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { gatewaySecrets, makeKeys, send, toolSecrets } from "./checks.mjs";

const EDGE = fileURLToPath(new URL("..", import.meta.url));
const WRANGLER = join(EDGE, "node_modules", "wrangler", "bin", "wrangler.js");
const GONE = /does not exist on your account|code: (10007|10090)\b/;
const DELAY = 4; // seconds: longer than here, because every request takes longer
const SIGNALS = ["SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT"]; // Ctrl-C, a polite stop, a closed window, Ctrl-\

/** Cloudflare's upload tool. */
export function runWrangler(words, folder, program = WRANGLER, patience = 180_000) {
  // Only what it needs. If it notices that an AI agent runs it, it registers a public name for the account without asking.
  const own = Object.fromEntries(Object.entries(process.env).filter(([name]) => /^(HOME|PATH|USER|LOGNAME|TMPDIR|LANG|XDG_CONFIG_HOME|CLOUDFLARE_ACCOUNT_ID|PRETEND_\w+)$/.test(name)));
  const report = join(folder, `report-${randomBytes(4).toString("hex")}.json`);
  const { status, stdout, stderr, pid, error } = spawnSync(process.execPath, [program, ...words], {
    cwd: EDGE, encoding: "utf8", timeout: patience, killSignal: "SIGKILL", stdio: ["ignore", "pipe", "pipe"],
    detached: true, // Ctrl-C reaches every program in the terminal, and would break off a removal halfway
    env: { ...own, WRANGLER_HIDE_BANNER: "true", WRANGLER_SEND_METRICS: "false", WRANGLER_OUTPUT_FILE_PATH: report },
  });
  if (error && pid) try { process.kill(-pid, "SIGKILL"); } catch { /* it has ended */ } // or it might still upload something later
  const lines = (existsSync(report) ? readFileSync(report, "utf8") : "").split("\n").flatMap((line) => {
    try { return [JSON.parse(line)]; } catch { return []; } // broken off halfway
  });
  return { code: status ?? 1, output: `${stdout}${stderr}${error ? ` ${error.message}` : ""}`, addresses: lines.find((line) => line?.type === "deploy")?.targets ?? [] };
}

/** The end of what a program said, without who owns the account. */
const short = (output) => output.replace(/\x1b\[[\d;]*m/g, "").replace(/[\w.+-]+@[\w-]+(\.[\w-]+)+/g, "<email>").replace(/\b[0-9a-f]{32}\b/g, "<account>").trim().slice(-1200);

/** A Ctrl-C that came while the upload tool was working is heard here. */
const moment = () => new Promise((later) => setTimeout(later, 20));

/** A new address takes a moment to work everywhere, so ask until the whole way has worked 15 times in a row. */
async function untilReady({ gateway, tools, keys }) {
  const until = Date.now() + 180_000;
  for (let good = 0, last = "nothing"; good < 15;) {
    if (Date.now() > until) throw new Error(`the new addresses don't work after 3 minutes: ${short(last)}`);
    const answers = await Promise.all([
      send(tools, "/seen", keys.real), send(gateway, "/pending", keys.person),
      send(gateway, "/mcp/desk", keys.agents.reader, { jsonrpc: "2.0", id: 1, method: "tools/list" }), // through the gateway to the tools
    ]).catch((problem) => [{ status: String(problem), text: "" }]);
    good = answers.every((one) => one.status === 200) ? good + 1 : 0;
    last = answers.map((one) => `${one.status} ${one.text.slice(0, 120)}`).join(" and ");
    await new Promise((later) => setTimeout(later, good ? 1000 : 2000));
  }
}

export async function onCloudflare(work, { wrangler = runWrangler, ready = untilReady, say = console.log, pause = 3000 } = {}) {
  const mark = randomBytes(4).toString("hex"), keys = makeKeys(), folder = mkdtempSync(join(tmpdir(), "pullpin-try-"));
  const nameOf = (what) => `pullpin-try-${what}-${mark}`;
  const uploaded = [], trouble = [], cutOff = new Set();

  const rest = () => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, pause);
  const look = (name) => wrangler(["deployments", "list", "--name", name], folder);
  /** An upload that was cut off here may still arrive there, so look a few times more before calling it gone. */
  const staysGone = (name) => {
    for (let looks = cutOff.has(name) ? 5 : 0; looks > 0; looks--) {
      rest();
      if (!GONE.test(look(name).output)) return false;
    }
    return true;
  };
  const put = async (what, config, secrets) => {
    const name = nameOf(what), file = join(folder, `${what}.json`);
    writeFileSync(file, JSON.stringify(secrets), { mode: 0o600 });
    say(`uploading ${name}`); // said and noted before the upload: one that breaks off may have left something online
    uploaded.push(name);
    cutOff.add(name); // until the command says that it worked
    const { code, output, addresses } = wrangler(["deploy", "--config", config, "--name", name, "--secrets-file", file], folder);
    rmSync(file);
    await moment();
    const address = addresses.map((one) => one.replace(/^(?!https?:)/, "https://")).find((one) => /^https:\/\/[\w.-]+\.workers\.dev$/.test(one));
    if (code || !address) {
      const hint = /register a workers\.dev subdomain/.test(output) ? "\nFirst choose your public name in Cloudflare's dashboard, under Workers & Pages." : "";
      throw new Error(`uploading ${name} failed: ${short(output) || "no address came back"}${hint}`);
    }
    cutOff.delete(name);
    return address;
  };

  // Nothing can interrupt this: signals are only heard once it is done.
  const takeDown = () => {
    for (const name of uploaded.splice(0)) {
      let left, output;
      for (let attempt = 0; attempt < 3; attempt++) {
        if (attempt) rest();
        left = "MAY STILL BE ONLINE";
        try {
          output = wrangler(["delete", name, "--force"], folder).output;
          // Don't trust the command's own word, in either direction: ask whether it is gone.
          const { code, output: found } = look(name);
          if (GONE.test(found) && staysGone(name)) left = "";
          else if (code === 0) left = "STILL ONLINE";
        } catch (problem) { output = String(problem); } // the other one must still be removed
        if (!left) break;
      }
      if (left) trouble.push(`${left}: ${name}. Delete it yourself in Cloudflare's dashboard, under Workers & Pages. (${short(output)})`);
      else say(`removed: ${name}${cutOff.has(name) ? ". Its upload broke off, so look in the dashboard again in a few minutes" : ""}`);
    }
    rmSync(folder, { recursive: true, force: true });
  };

  const stopped = () => {
    takeDown();
    for (const one of trouble) console.error(one);
    process.exit(130);
  };
  const ignore = () => {}; // after the window is closed there is nobody to tell, and that must not stop the removal
  for (const out of [process.stdout, process.stderr]) out.on("error", ignore);
  for (const signal of SIGNALS) process.on(signal, stopped);
  let result;
  try {
    // First see whether we can tell that something is gone. If not, better not put it up.
    const { output } = look(nameOf("tools"));
    await moment();
    if (!GONE.test(output)) throw new Error(`Cloudflare doesn't answer as expected, so nothing was uploaded: ${short(output)}`);
    const tools = await put("tools", "online/tools.toml", toolSecrets(keys));
    const gateway = await put("gateway", "wrangler.toml", gatewaySecrets(keys, tools, DELAY));
    await ready({ gateway, tools, keys });
    result = await work({ gateway, tools, keys, delay: DELAY });
  } catch (problem) {
    trouble.push(problem.message);
  }
  takeDown();
  await moment(); // after a Ctrl-C during the removal this is where it ends, when all is done
  for (const signal of SIGNALS) process.off(signal, stopped);
  for (const out of [process.stdout, process.stderr]) out.off("error", ignore);
  if (trouble.length) throw new Error(trouble.join("\n"));
  return result;
}
