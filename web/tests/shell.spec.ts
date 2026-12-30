import { test, expect } from "./fixture";
test("navegação por teclado e histórico", async ({ page, paired }) => {
  const external: string[] = [];
  page.on("request", (r) => {
    if (!r.url().startsWith(paired)) external.push(r.url());
  });
  await page.reload();
  const nav = page.getByRole("navigation");
  await expect(nav).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByText("Pular para o conteúdo")).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#laboratorio/);
  await nav.getByText("Recursos").click();
  await page.goBack();
  await expect(page).toHaveURL(/#laboratorio/);
  await page.goForward();
  await expect(page).toHaveURL(/#recursos/);
  await page.goto(paired + "/#desconhecido");
  await expect(page.getByText("Página não encontrada")).toBeVisible();
  await nav.getByText("Início").click();
  for (const width of [1440, 768, 360]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(
      page.getByRole("heading", { name: "Visão geral" }),
    ).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: "../.local/web/home-" + width + ".png",
      fullPage: true,
    });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.evaluate(() => {
    document.body.style.zoom = "200%";
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  expect(external).toEqual([]);
});
test("falha e pareamento", async ({ page, local }) => {
  await page.route("**/api/v1/health", (route) => route.abort(), { times: 1 });
  await page.goto(local.url);
  await page.getByRole("button", { name: "Tentar novamente" }).click();
  await page.getByLabel("Código de pareamento").fill("incorreto");
  await page.getByRole("button", { name: "Conectar" }).click();
  await expect(page.getByRole("alert")).toContainText("Código inválido");
  await page.screenshot({ path: "../.local/web/pair.png" });
});
