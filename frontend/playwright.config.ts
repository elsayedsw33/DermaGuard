import { env } from "node:process";
import { defineConfig } from "@playwright/test";

const target = new URL(env.DEMO_E2E_URL ?? "http://127.0.0.1:5173");
if (
  target.protocol !== "http:" ||
  !["127.0.0.1", "localhost", "[::1]"].includes(target.hostname)
) {
  throw new Error("DEMO_E2E_URL must point to the local synthetic demo.");
}

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.e2e.ts",
  timeout: 8 * 60_000,
  expect: { timeout: 15_000 },
  reporter: [["list", { printSteps: true }]],
  use: {
    baseURL: target.origin,
    browserName: "chromium",
    channel: env.DEMO_E2E_CHANNEL,
    locale: "en-US",
    actionTimeout: 15_000,
    navigationTimeout: 15_000,
  },
});
