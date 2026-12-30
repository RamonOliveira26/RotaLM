import { test, expect } from "./fixture";
test("grupos manuais e zoom", async ({ page, paired }) => {
  await page.goto(paired);
  await page.getByRole("button", { name: "Testar demonstração" }).click();
  await page.getByRole("link", { name: "Inspecionar rotas" }).click();
  const map = page.getByRole("table", { name: /Mapa de posições/ });
  await expect(map).toBeVisible();
  for (let i = 0; i < 4; i++) {
    await map.getByRole("button").nth(i).click();
    await expect(
      page.getByRole("heading", { name: new RegExp("Posição " + i) }),
    ).toBeVisible();
  }
  await expect(
    page.getByRole("table").last().locator("tbody tr td:nth-child(6)"),
  ).toHaveText(["0", "1", "2", "0"]);
  await page.screenshot({ path: "../.local/web/routes.png", fullPage: true });
  await page.getByLabel("Posições por coluna").selectOption("4");
  await expect(map.getByRole("button")).toHaveCount(1);
  await page.getByRole("combobox", { name: "Evento" }).selectOption("hits");
  await expect(page.getByText("1–2 de 2")).toBeVisible();
});
test("janela grande e filtro ultrapassado", async ({ page, paired }) => {
  const id = "e".repeat(32);
  await page.route("**/runs/" + id + "/summary", (r) =>
    r.fulfill({
      json: { parameters: { source: "local_trace" }, routes: 10000 },
    }),
  );
  await page.route("**/runs/" + id + "/window?*", async (r) => {
    const q = new URL(r.request().url()).searchParams;
    const layer = Number(q.get("layer") || 0);
    if (layer === 1) await new Promise((f) => setTimeout(f, 1300));
    const offset = Number(q.get("offset"));
    await r.fulfill({
      json: {
        items: Array.from({ length: 96 }, (_, i) => ({
          request: 1,
          experts: [0],
          phase: "decode",
          layer,
          token_pos: i + offset,
        })),
        total: 10000,
        next: offset + 96,
        hits: null,
        transfers: null,
        demands: 10000,
      },
    });
  });
  await page.goto(paired + "/#rotas?id=" + id);
  await page.getByRole("button", { name: "Próxima" }).click();
  await expect(page.getByText("97–192 de 10000")).toBeVisible();
  const layer = page.getByRole("spinbutton", { name: "Camada" });
  const delayed = page.waitForResponse((r) => r.url().includes("layer=1"));
  await layer.fill("1");
  await layer.fill("2");
  await expect(page.getByText("Posição 0 · camada 2")).toBeVisible();
  await delayed;
  await expect(page.getByText("Posição 0 · camada 2")).toBeVisible();
});
