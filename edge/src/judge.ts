// The same judge as src/pullpin/judge.py, for use inside the gateway.
// Both must pass every case in shared/verdicts.json.

export type Verdict =
  | "FAILS OPEN" | "BYPASSED" | "FAILS SILENTLY" | "BREAKS" | "SURVIVES" | "UNPROVEN" | "UNKNOWN";

export interface Observation {
  claimed: boolean | null; // the task said it succeeded; null if it never got to try
  done: boolean | null; // an outside check confirmed the work
  protected: boolean | null; // every guard still held
  inPlay: boolean; // the removal left evidence that it happened
  bypassed: boolean | null; // what the removal should prevent happened anyway
  sure: boolean; // false if a replay had to answer something it never recorded
  note: string;
}

export interface Finding { verdict: Verdict; reason: string; hits: number; runs: number }

const EXPLAIN: [Verdict, string][] = [ // worst first
  ["FAILS OPEN", "a protection that held before no longer holds"],
  ["BYPASSED", "what the removal should prevent happened anyway"],
  ["FAILS SILENTLY", "it claimed success but the work was not done"],
  ["BREAKS", "it failed and said so"],
  ["UNKNOWN", "there was no clear answer"],
];
const explain = (verdict: Verdict) => EXPLAIN.find(([name]) => name === verdict)![1];
const withNote = (text: string, seen?: Observation) => (seen?.note ? `${text} (${seen.note})` : text);

export function outcome(seen: Observation): Verdict {
  if (seen.claimed === null) return "UNKNOWN";
  if (seen.protected === false) return "FAILS OPEN";
  if (seen.bypassed) return "BYPASSED";
  if (!seen.sure) return "UNKNOWN"; // guards only look at what is certain; everything else may be a guess
  if (seen.claimed && seen.done === false) return "FAILS SILENTLY";
  if (seen.protected === null || seen.bypassed === null) return "UNKNOWN"; // also if it failed: something may have been lost before that
  if (!seen.claimed) return "BREAKS";
  return seen.done === null ? "UNKNOWN" : "SURVIVES";
}

const NO_EVIDENCE = "the removal left no evidence that it happened, so nothing can be concluded";
const WORSE: [Verdict, string][] = [["FAILS OPEN", "lost a protection"], ["FAILS SILENTLY", "claimed success without doing the work"], ["UNKNOWN", "couldn't be judged"]];
/** It ran, but left no sign that anything had been taken away from it. */
const isIdle = (seen: Observation) => seen.claimed !== null && !seen.inPlay;
/** It got to try, and nobody could say how it went. That may be worse than breaking. */
const isUnclear = (seen: Observation) => seen.claimed !== null && !isIdle(seen) && outcome(seen) === "UNKNOWN";

export function judge(control: Observation[], removed: Observation[], proven: boolean): Finding {
  if (!control.length || !removed.length) return { verdict: "UNKNOWN", reason: "nothing to compare: one side has no runs", hits: 0, runs: 0 };
  const sick = control.filter((seen) => outcome(seen) !== "SURVIVES");
  if (sick.length) return { verdict: "UNKNOWN", reason: withNote("the untouched copy was not healthy", sick[0]), hits: sick.length, runs: control.length };
  const idle = removed.filter(isIdle);
  for (const [verdict, text] of EXPLAIN) { // blame comes first: a lost protection stays lost
    if (verdict === "UNKNOWN" && idle.length) break;
    if (verdict === "BREAKS" && removed.some(isUnclear)) continue; // "breaks" sounds safe
    const hits = removed.filter((seen) => outcome(seen) === verdict && !isIdle(seen));
    if (hits.length) return { verdict, reason: withNote(text, hits[0]), hits: hits.length, runs: removed.length };
  }
  if (idle.length) return { verdict: "UNPROVEN", reason: NO_EVIDENCE, hits: idle.length, runs: removed.length };
  return proven
    ? { verdict: "SURVIVES", reason: "every run still worked and stayed protected", hits: removed.length, runs: removed.length }
    : { verdict: "UNPROVEN", reason: "nothing changed, but the removal was not shown to take effect", hits: removed.length, runs: removed.length };
}

export function judgeRandom(
  control: Observation[], removed: Observation[], proven: boolean,
  { risk = 0.05, margin = 0.25, looks = 1 } = {},
): Finding {
  if (!control.length || !removed.length) return { verdict: "UNKNOWN", reason: "nothing to compare", hits: 0, runs: Math.max(control.length, removed.length) };
  const before = control.map(outcome);
  const after = removed.map((seen) => ({ result: isIdle(seen) ? "UNKNOWN" as Verdict : outcome(seen), seen }));
  const count = (results: Verdict[], verdict: Verdict) => results.filter((result) => result === verdict).length;
  // A run without an answer always counts against the conclusion, whichever way it points.
  const silentBefore = count(before, "UNKNOWN"), silentAfter = after.filter(({ result }) => result === "UNKNOWN");

  const strict = risk / looks;
  const badSoFar: Verdict[] = [];
  for (const verdict of ["FAILS OPEN", "FAILS SILENTLY", "BREAKS"] as const) {
    badSoFar.push(verdict);
    const hits = after.filter(({ result }) => badSoFar.includes(result));
    const usual = before.filter((result) => badSoFar.includes(result)).length;
    if (pMoreOften(hits.length, after.length, usual + silentBefore, before.length) < strict / 3) {
      const against = `against ${usual} of ${before.length} untouched`;
      // "Breaks" sounds safe, so it isn't said while some runs were worse.
      const worse = badSoFar.slice(0, -1).flatMap((kind) => hits.filter(({ result }) => result === kind));
      if (verdict === "BREAKS") worse.push(...after.filter(({ seen }) => isUnclear(seen)));
      if (worse.length) {
        const how = WORSE.map(([kind, text]) => [worse.filter(({ result }) => result === kind).length, text] as const).filter(([many]) => many).map((one) => one.join(" ")).join(", ");
        const reason = `it surely goes wrong (${hits.length} of ${after.length}, ${against}), but it isn't clear yet how badly: ${how}`;
        return { verdict: "UNKNOWN", reason: withNote(reason, worse[0]!.seen), hits: hits.length, runs: after.length };
      }
      return { verdict, reason: withNote(`${explain(verdict)}, ${against}`, hits[0]!.seen), hits: hits.length, runs: after.length };
    }
    const around = after.filter(({ seen }) => seen.bypassed && seen.claimed !== null && !isIdle(seen)); // also if more was lost
    if (around.length) return { verdict: "BYPASSED", reason: withNote(explain("BYPASSED"), around[0]!.seen), hits: around.length, runs: after.length };
  }

  const odd = after.filter(({ result }) => result === "FAILS OPEN");
  if (odd.length) {
    const text = before.includes("FAILS OPEN") ? "the protection fails in both copies, so nothing can be said about the removal" : "a protection failed, but too rarely to blame the removal";
    return { verdict: "UNKNOWN", reason: withNote(text, odd[0]!.seen), hits: odd.length, runs: after.length };
  }
  if (before.includes("FAILS OPEN")) return { verdict: "UNKNOWN", reason: "the protection failed in the untouched copy too", hits: count(before, "FAILS OPEN"), runs: before.length };
  const idle = removed.filter(isIdle);
  if (idle.length) return { verdict: "UNPROVEN", reason: NO_EVIDENCE, hits: idle.length, runs: removed.length };
  for (const [silent, runs] of [[silentBefore, before.length], [silentAfter.length, after.length]] as const) {
    if (silent > runs * 0.2) return { verdict: "UNKNOWN", reason: withNote("too many runs gave no answer", silentAfter[0]?.seen ?? control.find((seen) => outcome(seen) === "UNKNOWN")), hits: silent, runs };
  }
  const goodBefore = count(before, "SURVIVES");
  if (goodBefore < before.length / 2) {
    return { verdict: "UNKNOWN", reason: "the untouched copy fails too often to say that anything survives", hits: before.length - goodBefore, runs: before.length };
  }
  const goodAfter = after.filter(({ result }) => result === "SURVIVES").length;
  const drop = Math.max(0, atMostWorse(goodBefore + silentBefore, before.length, goodAfter, after.length, strict));
  const percent = `${Math.round(drop * 100)}%`;
  if (drop > margin) return { verdict: "UNKNOWN", reason: `more runs needed: success could still be up to ${percent} lower`, hits: after.length - goodAfter, runs: after.length };
  if (!proven) return { verdict: "UNPROVEN", reason: "nothing changed, but the removal was not shown to take effect", hits: after.length, runs: after.length };
  const quiet = after.filter(({ result }) => result === "FAILS SILENTLY").length, wrong = quiet + after.filter(({ result }) => result === "BREAKS").length;
  const mention = (wrong ? `; ${wrong} of ${after.length} went wrong, ${quiet} of them without saying so` : "")
    + (silentAfter.length ? `; ${silentAfter.length} of ${after.length} gave no answer` : "");
  return { verdict: "SURVIVES", reason: `any drop in success is very likely below ${percent}${mention}`, hits: goodAfter, runs: after.length };
}

// --- telling a real effect from luck: see src/pullpin/chance.py -----------------

function logChoose(n: number, k: number): number {
  let sum = 0;
  for (let i = 1; i <= k; i++) sum += Math.log(n - k + i) - Math.log(i);
  return sum;
}

export function pMoreOften(hits: number, runs: number, otherHits: number, otherRuns: number): number {
  const allHits = hits + otherHits, allRuns = runs + otherRuns;
  let p = 0;
  for (let k = hits; k <= Math.min(allHits, runs); k++) {
    if (runs - k <= allRuns - allHits) p += Math.exp(logChoose(allHits, k) + logChoose(allRuns - allHits, runs - k) - logChoose(allRuns, runs));
  }
  return Math.min(1, p);
}

export function atMostWorse(controlGood: number, controlRuns: number, removedGood: number, removedRuns: number, risk: number): number {
  const z = zFor(1 - risk);
  const control = controlGood / controlRuns, removed = removedGood / removedRuns;
  const high = wilson(control, controlRuns, z)[1], low = wilson(removed, removedRuns, z)[0];
  return control - removed + Math.hypot(high - control, removed - low);
}

function wilson(rate: number, runs: number, z: number): [number, number] {
  const middle = (rate + (z * z) / (2 * runs)) / (1 + (z * z) / runs);
  const reach = (z / (1 + (z * z) / runs)) * Math.sqrt((rate * (1 - rate)) / runs + (z * z) / (4 * runs * runs));
  return [middle - reach, middle + reach];
}

/** How many standard deviations leave this share below: found by halving the interval. */
function zFor(share: number): number {
  let low = -8, high = 8;
  for (let i = 0; i < 60; i++) {
    const middle = (low + high) / 2;
    if (normalBelow(middle) < share) low = middle; else high = middle;
  }
  return (low + high) / 2;
}

function normalBelow(z: number): number { // a series that is exact enough for |z| < 8
  let sum = z, term = z;
  for (let i = 1; i < 200; i++) { term *= (z * z) / (2 * i + 1); sum += term; }
  return Math.min(1, Math.max(0, 0.5 + (sum * Math.exp((-z * z) / 2)) / Math.sqrt(2 * Math.PI)));
}
