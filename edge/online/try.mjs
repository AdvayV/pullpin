// Try the gateway over a real connection.
//
//   node online/try.mjs                    on this computer. No account needed
//   node online/try.mjs cloudflare         says what would go online, and stops
//   node online/try.mjs cloudflare --yes   on Cloudflare's network: put it up, try it, take it down
import { checks } from "./checks.mjs";
import { onCloudflare } from "./cloudflare.mjs";
import { onThisComputer } from "./local.mjs";

const [where = "here", yes, ...more] = process.argv.slice(2);
if (!["here", "cloudflare"].includes(where) || ![undefined, "--yes"].includes(yes) || more.length) {
  console.error("use: node online/try.mjs [cloudflare [--yes]]");
  process.exit(2);
}
if (where === "cloudflare" && !yes) {
  console.log(`This would put two programs on your Cloudflare account for a few minutes:

  pullpin-try-tools-...     pretend tools. They move no money and only write down what reached them
  pullpin-try-gateway-...   the gateway, with settings and keys made for this one try

Anyone on the internet could open their addresses, but without a key they answer "401" and nothing
else. No real key, name or data goes along. The address holds your account's workers.dev name, so
check that you like it: Cloudflare's dashboard, Workers & Pages, "Your subdomain".

Afterwards the script removes both, also after an error or Ctrl-C, and checks that they are gone.
Only if your computer loses power or its connection in the middle, look in Cloudflare's dashboard,
under Workers & Pages, and delete what starts with "pullpin-try-" yourself.
To go ahead: node online/try.mjs cloudflare --yes`);
  process.exit(0);
}
const start = Date.now();
let results = [];
const work = async (place) => { // shown at once: if removing goes wrong afterwards, the results shouldn't be lost
  results = await checks(place);
  for (const { name, ok, why } of results) console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : `\n       ${why}`}`);
};
await (where === "cloudflare" ? onCloudflare(work) : onThisComputer(work)).catch((problem) => {
  console.error(problem.message);
  process.exit(1);
});
const failed = results.filter((one) => !one.ok).length;
console.log(`\n${results.length} checks ${where === "cloudflare" ? "on Cloudflare's network" : "on this computer"}, ${failed ? `${failed} failed` : "all passed"} (${Math.round((Date.now() - start) / 1000)} seconds)`);
process.exit(failed ? 1 : 0);
