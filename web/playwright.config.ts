import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  timeout: 120000,
  expect: { timeout: 25000 },
  use: {
    browserName: "chromium",
    channel:
      process.env.ROTALM_BROWSER ??
      (process.platform === "win32" ? "chrome" : undefined),
    headless: true,
    viewport: { width: 1440, height: 900 },
    locale: "pt-BR",
    contextOptions: { reducedMotion: "reduce" },
  },
  reporter: "list",
});
