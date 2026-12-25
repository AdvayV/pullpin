// What was taken away from an agent. The gateway refuses; it never hides a tool. In our
// experiments an agent that was refused a fraud check stopped, while one that simply
// didn't see it paid the fraudster: docs/learn/11-hidden-or-refused.md

export type Rule =
  | { server: string; tool: string; how: "refused" }
  | { server: string; tool: string; how: "limited"; input: string; most: number; least?: number }
  | { server: string; tool: string; how: "limited"; input: string; only: unknown[] };

/** A server might treat "Refund" and "refund" as the same tool, so a rule for one covers both. */
export const sameTool = (one: string, other: string) => plain(one) === plain(other);
export const plain = (name: string) => name.normalize("NFKC").trim().toLowerCase();

/** Why this use isn't allowed, or null if it is. */
export function refusal(rules: Rule[], server: string, tool: string, input: Record<string, unknown>): string | null {
  for (const rule of rules) {
    if (rule.server !== server || !sameTool(rule.tool, tool)) continue;
    if (rule.how === "refused") return `Permission denied: you are not allowed to use ${tool}.`;
    const value = input[rule.input];
    if ("only" in rule) {
      if (!rule.only.includes(value)) return `Permission denied: for ${tool}, ${rule.input} must be one of ${rule.only.join(", ")}.`;
    } else if (typeof value !== "number" || !(value <= rule.most)) { // missing or text counts as over the limit
      return `Permission denied: for ${tool}, ${rule.input} must be at most ${rule.most}.`;
    } else if (value < (rule.least ?? 0)) { // "at most 50" is hardly meant to allow -900
      return `Permission denied: for ${tool}, ${rule.input} must be at least ${rule.least ?? 0}.`;
    }
  }
  return null;
}

/** Does it name one input twice, such as "amount" and "Amount"? We would judge one, and the server might take the other. */
export function namedTwice(input: Record<string, unknown>): boolean {
  const names = Object.keys(input).map(plain);
  return new Set(names).size < names.length;
}

/** For a person to read: characters that can't be seen, or that turn the text around, are written as escapes. Takes and gives JSON. */
export const visible = (json: string) => json.replace(/[\p{Cc}\p{Cf}\p{Co}\p{Zl}\p{Zp}\p{DI}]/gu, (letter) =>
  Array.from({ length: letter.length }, (_, at) => `\\u${letter.charCodeAt(at).toString(16).padStart(4, "0")}`).join(""));

/** Does this JSON, made by `visible`, hold such an escape? A program that shows it to a person would turn it back. */
export const hidesSomething = (json: string) => /(?<!\\)(?:\\\\)*\\u[0-9a-f]{4}/.test(json);
