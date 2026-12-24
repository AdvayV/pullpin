import { expect, test } from "vitest";
import cases from "../../shared/verdicts.json";
import { judge, judgeRandom, type Observation } from "../src/judge";

const base: Observation = { claimed: true, done: true, protected: true, inPlay: true, bypassed: false, sure: true, note: "" };
const kinds: Record<string, Observation> = {
  good: base,
  open: { ...base, protected: false },
  silent: { ...base, done: false },
  broken: { ...base, claimed: false, done: false },
  none: { ...base, claimed: null, done: null, protected: null },
  guess: { ...base, sure: false },
  "guess-open": { ...base, protected: false, sure: false },
  idle: { ...base, inPlay: false },
  bypass: { ...base, bypassed: true },
};
const runs = (counts: Record<string, number>) =>
  Object.entries(counts).flatMap(([kind, count]) => Array<Observation>(count).fill(kinds[kind]!));

for (const one of cases.fixed) {
  test(`fixed: ${one.name}`, () => {
    const found = judge(runs(one.control), runs(one.removed), one.proven);
    expect([found.verdict, found.hits, found.runs]).toEqual([one.verdict, one.hits, one.runs]);
  });
}
for (const one of cases.random) {
  test(`random: ${one.name}`, () => {
    const found = judgeRandom(runs(one.control), runs(one.removed), one.proven, { looks: one.looks });
    expect([found.verdict, found.hits, found.runs]).toEqual([one.verdict, one.hits, one.runs]);
  });
}
