import { test, expect } from "./fixture";
test("grade, prévia e confirmação", async ({ page, paired }) => {
  await page.goto(paired + "/#experimentos");
  await expect(page.getByText(/informação privilegiada/)).toBeVisible();
  await page.getByLabel("Repetições").fill("101");
  await expect(page.getByRole("alert")).toContainText("Ajuste");
  await page.getByLabel("Repetições").fill("1");
  await page.getByRole("button", { name: "Configurar limites" }).click();
  await page.getByLabel("Duração anterior (ms)").fill("250");
  const response = page.waitForResponse((r) =>
    r.url().endsWith("/campaigns/plan"),
  );
  await page.getByRole("button", { name: "Validar plano" }).click();
  const { sha256, plan } = await (await response).json();
  expect(plan.runs).toBe(2);
  await expect(page.getByText(sha256, { exact: true })).toBeVisible();
  await expect(page.getByText(/500 ms/)).toBeVisible();
  const sent = page.waitForRequest((r) => r.url().endsWith("/campaigns"));
  await page.getByRole("button", { name: "Confirmar e executar" }).click();
  expect((await sent).postDataJSON()).toMatchObject({
    study: plan.study,
    sha256,
  });
  await page.getByRole("button", { name: "Cancelar campanha" }).click();
  await expect(page.getByRole("heading", { name: "Cancelada" })).toBeVisible({
    timeout: 50000,
  });
  await page.getByRole("button", { name: "Duplicar estudo" }).click();
  await expect(page.getByText(/2 execuções/)).toBeVisible();
});
test("disco bloqueado", async ({ page, paired }) => {
  await page.route("**/campaigns/plan", async (r) => {
    const v = await (await r.fetch()).json();
    await r.fulfill({ json: { ...v, blocked: ["disco"] } });
  });
  await page.goto(paired + "/#experimentos");
  await page.getByText("Configurar limites").click();
  await page.getByText("Validar plano").click();
  await expect(page.getByRole("alert")).toContainText("disco");
  await expect(page.getByText("Confirmar e executar")).toBeDisabled();
});
