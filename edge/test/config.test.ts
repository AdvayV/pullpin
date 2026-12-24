import { expect, test } from "vitest";
import { holder, sha256 } from "../src/config";

const ask = (authorization?: string) => new Request("https://gateway.example", { headers: authorization ? { authorization } : {} });

test("no key never equals a missing setting, even if the settings check were gone", () => {
  for (const missing of [undefined, null, ""]) {
    for (const said of [undefined, "Bearer ", "Bearer x", "Basic x"]) {
      expect(() => holder(ask(said), [["support", missing as any]]), `${missing} ${said}`).toThrow("unknown key");
    }
  }
  expect(holder(ask("Bearer right"), [["support", sha256("right")]])).toBe("support");
});
