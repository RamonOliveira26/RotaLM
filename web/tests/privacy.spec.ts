import { test, expect } from "./fixture";
test("dados efêmeros e interface sem rede externa", async ({
  page,
  local,
  context,
}) => {
  const outside: string[] = [];
  await context.route("**/*", (r) => {
    if (new URL(r.request().url()).origin === local.url) return r.continue();
    outside.push(r.request().resourceType());
    return r.abort();
  });
  await page.goto(local.url);
  await page.getByLabel("Código de pareamento").fill(local.code);
  await page.getByRole("button", { name: "Conectar" }).click();
  await expect(page.getByRole("navigation")).toBeVisible();
  await page.goto(local.url + "/#laboratorio");
  const bait = "rotalm-browser-input-089";
  await page.getByLabel("Prompt").fill(bait);
  await page.reload();
  await expect(page.getByLabel("Prompt")).not.toHaveValue(bait);
  const data = await page.evaluate(async () => ({
    session: { ...sessionStorage },
    local: { ...localStorage },
    cache: await caches.keys(),
    db: await indexedDB.databases(),
    cookies: document.cookie,
    control: (await fetch("/api/v1/examples")).headers.get("cache-control"),
  }));
  expect(data.cache).toEqual([]);
  expect(data.control).toBe("no-store");
  expect(JSON.stringify(data)).not.toContain(bait);
  expect(JSON.stringify(data)).not.toContain(local.code);
  expect(data.cookies).toBe("");
  expect(outside).toEqual([]);
});
