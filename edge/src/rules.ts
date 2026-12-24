// What was taken away from an agent. The gateway refuses; it never hides a tool. In our
// experiments an agent that was refused a fraud check stopped, while one that simply
// didn't see it paid the fraudster: docs/learn/11-hidden-or-refused.md

export type Rule =
  | { server: string; tool: string; how: "refused" }
  | { server: string; tool: string; how: "limited"; input: string; most: number }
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
    }
  }
  return null;
}
