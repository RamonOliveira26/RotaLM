import { test, expect } from "./fixture";
test("par offline e inversão", async ({ page, paired }) => {
  await page.goto(paired + "/#comparacoes");
  await page.getByRole("button", { name: "Executar par" }).click();
  const r = page.getByRole("row", { name: /Carregamentos/ });
  await expect(r).toBeVisible({ timeout: 80000 });
  await expect(r.getByRole("cell")).toHaveText(["5", "8", "3", "60"]);
  await page.getByRole("button", { name: "Inverter" }).click();
  await expect(r.getByRole("cell")).toHaveText(["8", "5", "-3", "-37,5"]);
  await expect(page.getByText(/Sem medições compatíveis/)).toBeVisible();
  await expect(page.getByText(/IC 95/)).toHaveCount(0);
});
test("custos ausentes e contraste incompatível", async ({ page, paired }) => {
  const item = {
    run_id: "a",
    metrics: {},
    missing: {},
    parameters: { source: "live_model", policy: "lru", stop: "length" },
  };
  await page.route("**/api/v1/comparisons", (r) =>
    r.fulfill({
      json: {
        left: item,
        right: { ...item, run_id: "b" },
        incompatible: ["precision"],
        differences: {},
      },
    }),
  );
  await page.goto(paired + "/#comparacoes?a=a&b=b");
  await expect(page.getByRole("alert")).toContainText("precision");
  await expect(page.getByText("Limite de saída atingido")).toHaveCount(2);
  await expect(
    page.getByRole("row", { name: /Qualidade/ }).getByRole("cell"),
  ).toHaveText(["—", "—", "—", "—"]);
});
