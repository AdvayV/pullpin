import { defineConfig } from "vitest/config";

// The usual 5 seconds are too few for a small, busy computer such as GitHub's: one test starts nine gateways in a row.
export default defineConfig({ test: { testTimeout: 30_000 } });
