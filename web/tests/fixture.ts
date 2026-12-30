import { writeFileSync } from "node:fs";
import { test as base, expect } from "@playwright/test";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { once } from "node:events";
import { resolve } from "node:path";
type Local = { url: string; code: string };
export const test = base.extend<{ local: Local; paired: string }>({
  local: async ({ request }, use) => {
    const child = spawn(
      process.env.ROTALM_PYTHON ??
        resolve(
          process.platform === "win32"
            ? "../.venv/Scripts/python.exe"
            : "../.venv/bin/python",
        ),
      ["../scripts/web_fixture.py"],
      { stdio: ["ignore", "pipe", "inherit"] },
    );
    let signal = "";
    const done = once(child, "exit");
    try {
      const lines = createInterface({ input: child.stdout });
      const [line] = await Promise.race([
        once(lines, "line"),
        done.then(() => {
          throw Error("Servidor indisponível");
        }),
      ]);
      const local: Local = JSON.parse(line);
      signal = JSON.parse(line).signal;
      await expect
        .poll(async () =>
          request
            .get(local.url + "/api/v1/health")
            .then((r) => r.status())
            .catch(() => 0),
        )
        .toBe(200);
      await use(local);
    } finally {
      if (signal) writeFileSync(signal, "");
      else child.kill();
      await done;
    }
  },
  paired: async ({ page, local }, use) => {
    await page.goto(local.url);
    await page.getByLabel("Código de pareamento").fill(local.code);
    await page.getByRole("button", { name: "Conectar" }).click();
    await expect(page.getByRole("navigation")).toBeVisible();
    await use(local.url);
  },
});
export { expect };
