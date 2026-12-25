// What the online test puts on Cloudflare must come down again, whatever happens.
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "vitest";
import { onCloudflare, runWrangler } from "../online/cloudflare.mjs";

function pretend(trouble: { account?: boolean; deploy?: RegExp; delete?: RegExp; crash?: RegExp; late?: RegExp; look?: boolean; brokenDelete?: boolean } = {}) {
  const online = new Set<string>(), words: string[] = [], secrets: string[] = [], files: string[] = [], said: string[] = [], folders = new Set<string>();
  let landing = "", looks = 0; // an upload that was cut off here, and still arrives there after a few looks
  const wrangler = (one: string[], folder: string) => {
    words.push(one.join(" ")); folders.add(folder);
    if (trouble.account === false) return { code: 1, output: "Not logged in, someone@example.com, account 0123456789abcdef0123456789abcdef", addresses: [] };
    const name = one[0] === "delete" ? one[1]! : one[one.indexOf("--name") + 1]!;
    if (one[0] === "deploy") {
      const file = one[one.indexOf("--secrets-file") + 1]!;
      files.push(file); secrets.push(readFileSync(file, "utf8"));
      expect(statSync(file).mode & 0o077).toBe(0); // only this user may read the keys
      expect(said.join()).toContain(name); // told before it goes up, in case the computer loses power
      if (trouble.late?.test(name)) { landing = name; return { code: 1, output: "timed out", addresses: [] }; }
      online.add(name); // Cloudflare may have it although the command fails
      if (trouble.deploy?.test(name)) return { code: 1, output: "upload broke off", addresses: [] };
      return { code: 0, output: "", addresses: [`https://${name}.example.workers.dev`] };
    }
    if (one[0] === "delete") {
      if (trouble.crash?.test(name)) throw new Error("the upload tool is missing");
      if (trouble.delete?.test(name)) return { code: 1, output: "no connection", addresses: [] };
      online.delete(name);
      return { code: trouble.brokenDelete ? 1 : 0, output: "", addresses: [] };
    }
    if (landing && name === landing && ++looks === 3) online.add(landing);
    if (trouble.look === false && files.length) return { code: 1, output: "no connection", addresses: [] };
    return online.has(name) ? { code: 0, output: "one deployment", addresses: [] } : { code: 1, output: "This Worker does not exist on your account. [code: 10007]", addresses: [] };
  };
  return { online, words, secrets, files, folders, said, wrangler, ready: async () => {}, say: (text: string) => said.push(text), pause: 0 };
}

test("afterwards nothing is online, and no file is left", async () => {
  const cloud = pretend();
  const result = await onCloudflare(async (where: any) => {
    expect(cloud.online.size).toBe(2);
    expect(where.gateway).toMatch(/^https:\/\/pullpin-try-gateway-[0-9a-f]{8}\.example\.workers\.dev$/);
    expect(cloud.files.map((file) => existsSync(file))).toEqual([false, false]); // the keys don't lie around while the checks run
    return ["fine"];
  }, cloud);
  expect(result).toEqual(["fine"]);
  expect([...cloud.online]).toEqual([]);
  expect([...cloud.folders].map((folder) => existsSync(folder))).toEqual([false]);
  for (const text of cloud.secrets) for (const value of Object.values(JSON.parse(text)) as string[]) expect([...cloud.words, ...cloud.said].join("\n")).not.toContain(value);
});

test("also if the checks break off, an upload fails, or removing reports an error although it worked", async () => {
  const checksBreak = pretend();
  await expect(onCloudflare(async () => { throw new Error("no network"); }, checksBreak)).rejects.toThrow("no network");
  expect([...checksBreak.online]).toEqual([]);
  for (const which of [/tools/, /gateway/]) {
    const uploadBreaks = pretend({ deploy: which });
    await expect(onCloudflare(async () => [], uploadBreaks)).rejects.toThrow("upload broke off");
    expect([...uploadBreaks.online]).toEqual([]);
  }
  const oddDelete = pretend({ brokenDelete: true });
  await onCloudflare(async () => [], oddDelete);
  expect([...oddDelete.online]).toEqual([]);
});

test("an upload that was cut off may still arrive a little later", async () => {
  for (const which of ["tools", "gateway"]) {
    const cloud = pretend({ late: new RegExp(which) });
    await expect(onCloudflare(async () => [], cloud)).rejects.toThrow("timed out");
    const name = cloud.said.find((line) => line.startsWith(`uploading pullpin-try-${which}`))!.split(" ")[1]!;
    for (let more = 0; more < 3; more++) cloud.wrangler(["deployments", "list", "--name", name], ""); // it has arrived by now, whether we waited or not
    expect([...cloud.online]).toEqual([]);
    expect(cloud.said.find((line) => line.startsWith(`removed: ${name}`))).toContain("look in the dashboard again"); // no number of looks is enough to be sure
    expect(cloud.said.filter((line) => line.startsWith("removed")).length).toBe(which === "tools" ? 1 : 2);
  }
});

test("if something can't be removed, it says so, and still removes the other one", async () => {
  for (const which of ["tools", "gateway"]) {
    const cloud = pretend({ delete: new RegExp(which) });
    await expect(onCloudflare(async () => { throw new Error("the first problem"); }, cloud)).rejects.toThrow(
      new RegExp(`the first problem[^]*STILL ONLINE: pullpin-try-${which}-[0-9a-f]{8}`));
    expect([...cloud.online].map((name) => name.split("-")[2])).toEqual([which]);
    expect(cloud.words.filter((one) => one.startsWith("delete")).length).toBe(4); // three tries, and one for the other
  }
  const crash = pretend({ crash: /tools/ });
  await expect(onCloudflare(async () => [], crash)).rejects.toThrow(/MAY STILL BE ONLINE: pullpin-try-tools-.*the upload tool is missing/);
  expect([...crash.online].map((name) => name.split("-")[2])).toEqual(["tools"]);
  // It mustn't say "removed" if it couldn't look, nor "still online".
  await expect(onCloudflare(async () => [], pretend({ look: false }))).rejects.toThrow(/MAY STILL BE ONLINE: pullpin-try-tools.*[^]*MAY STILL BE ONLINE: pullpin-try-gateway/);
});

test("without a working account nothing goes up, and nothing private is printed", async () => {
  const cloud = pretend({ account: false });
  const problem = await onCloudflare(async () => [], cloud).catch((error: Error) => error.message);
  expect(problem).toMatch(/nothing was uploaded.*Not logged in/);
  expect(problem).not.toMatch(/ONLINE|someone@|0123456789abcdef/);
  expect(cloud.words.length).toBe(1);
});

test("an upload tool that hangs, or leaves half a report, changes nothing", async () => {
  const stand = new URL("pretend-wrangler.mjs", import.meta.url).pathname;
  for (const trouble of ["hangs", "half a report"]) {
    const cloud = mkdtempSync(join(tmpdir(), "pullpin-pretend-")), said: string[] = [], start = Date.now();
    process.env.PRETEND_CLOUD = cloud; process.env.PRETEND_TROUBLE = trouble;
    try {
      const wrangler = (words: string[], folder: string) => runWrangler(words, folder, stand, 1500);
      const done = onCloudflare(async () => "fine", { wrangler, ready: async () => {}, say: (text: string) => said.push(text), pause: 0 });
      if (trouble === "hangs") await expect(done).rejects.toThrow(/uploading pullpin-try-tools-.* failed/);
      else expect(await done).toBe("fine");
      expect(readdirSync(cloud)).toEqual(["log"]); // nothing is online
      expect(Date.now() - start).toBeLessThan(7_000);
    } finally {
      delete process.env.PRETEND_CLOUD; delete process.env.PRETEND_TROUBLE;
      rmSync(cloud, { recursive: true });
    }
  }
}, 40_000);

/** The whole thing as a program of its own, interrupted like a person would: the signal reaches every program in the terminal. */
async function interrupted(signal: NodeJS.Signals, ...moments: { said: string; after?: number }[]) {
  const cloud = mkdtempSync(join(tmpdir(), "pullpin-pretend-"));
  const program = `
    import { onCloudflare, runWrangler } from ${JSON.stringify(new URL("../online/cloudflare.mjs", import.meta.url).href)};
    const wrangler = (words, folder) => runWrangler(words, folder, ${JSON.stringify(new URL("pretend-wrangler.mjs", import.meta.url).pathname)});
    await onCloudflare(() => { console.log("working"); return new Promise((later) => setTimeout(later, 1000)); }, { wrangler, ready: async () => {}, pause: 0 });`;
  try {
    const running = spawn(process.execPath, ["--input-type=module", "-e", program], { env: { ...process.env, PRETEND_CLOUD: cloud, CLAUDECODE: "1", AGENT_NOTICED: "1" }, detached: true, stdio: ["ignore", "pipe", "pipe"] });
    let said = "";
    const timers = moments.map(({ said: wanted, after = 100 }) => {
      const timer = setInterval(() => {
        const log = existsSync(join(cloud, "log")) ? readFileSync(join(cloud, "log"), "utf8") : "";
        if (!(said + log).includes(wanted)) return;
        clearInterval(timer);
        setTimeout(() => { try { process.kill(-running.pid!, signal); } catch { /* it has ended */ } }, after);
      }, 20);
      return timer;
    });
    running.stdout.on("data", (part) => { said += part; });
    running.stderr.on("data", (part) => { said += part; });
    await new Promise((done) => running.on("close", done));
    timers.forEach(clearInterval);
    return { left: readdirSync(cloud).filter((name) => name !== "log"), log: readFileSync(join(cloud, "log"), "utf8").trim().split("\n"), said };
  } finally {
    rmSync(cloud, { recursive: true });
  }
}

test("Ctrl-C or a closed window takes everything down first, whenever it comes", async () => {
  const all = await Promise.all([
    interrupted("SIGINT", { said: "deployments" }), // before anything is uploaded
    interrupted("SIGINT", { said: "deploy tools" }),
    interrupted("SIGINT", { said: "deploy gateway" }),
    interrupted("SIGINT", { said: "working" }),
    interrupted("SIGTERM", { said: "working" }),
    interrupted("SIGHUP", { said: "working" }),
    interrupted("SIGQUIT", { said: "working" }), // Ctrl-\\
    interrupted("SIGINT", { said: "delete tools" }), // while it is removing them anyway
    interrupted("SIGINT", { said: "working" }, { said: "delete tools" }, { said: "delete gateway" }), // an impatient person
  ]);
  for (const { left, log, said } of all) {
    expect(left).toEqual([]);
    for (const what of ["tools", "gateway"]) {
      expect(log.filter((line) => line === `delete ${what}`).length).toBe(log.filter((line) => line === `deploy ${what}`).length);
      if (log.includes(`deploy ${what}`)) expect(said).toMatch(new RegExp(`removed: pullpin-try-${what}`));
    }
  }
  expect(all[0]!.log).toEqual(["deployments"]);
  expect(all[1]!.log.slice(1, 3)).toEqual(["deploy tools", "delete tools"]); // and it doesn't go on uploading
}, 30_000);
