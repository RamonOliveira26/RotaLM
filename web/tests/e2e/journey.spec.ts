import { test, expect } from "../fixture";
test("primeira visita offline até o histórico", async ({ page, local }) => {
  test.setTimeout(420000);
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error" && !m.text().includes("401"))
      problems.push(m.text());
  });
  page.on("response", (r) => {
    if (
      r.status() >= 400 &&
      !(r.status() === 401 && r.url().endsWith("/capabilities"))
    )
      problems.push(r.url());
  });
  await page.route("**/*", (route) => {
    const url = route.request().url();
    if (new URL(url).origin === local.url) return route.continue();
    problems.push(url);
    return route.abort();
  });
  await page.goto(local.url + "/#inicio");
  await page.getByLabel("Código de pareamento").fill(local.code);
  await page.getByRole("button", { name: "Conectar" }).press("Enter");
  const nav = page.getByRole("navigation", { name: "Principal" });
  const main = page.getByRole("main");
  await expect(main).toBeVisible();
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const demo = button("Testar demonstração");
  await expect(demo).toBeVisible();
  expect(
    await demo.evaluate((e) => {
      const s = getComputedStyle(e);
      const lum = (c: string) =>
        c
          .match(/\d+/g)!
          .slice(0, 3)
          .map(Number)
          .map((x) => x / 255)
          .map((x) => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4))
          .reduce((a, x, i) => a + x * [0.2126, 0.7152, 0.0722][i], 0);
      const [a, b] = [lum(s.color), lum(s.backgroundColor)].sort(
        (a, b) => a - b,
      );
      return (b + 0.05) / (a + 0.05);
    }),
  ).toBeGreaterThanOrEqual(4.5);
  await demo.press("Enter");
  await expect(page.getByText("3 acertos em 8 pedidos")).toBeVisible({
    timeout: 90000,
  });
  await page.getByRole("link", { name: "Inspecionar rotas" }).click();
  await page.reload();
  await page.getByRole("combobox", { name: "Evento" }).selectOption("hits");
  await expect(page.getByText("1–2 de 2")).toBeVisible();
  await nav.getByText("Comparações").click();
  await button("Executar par").click();
  await expect(
    page.getByRole("row", { name: /Carregamentos/ }).getByRole("cell"),
  ).toHaveText(["5", "8", "3", "60"], { timeout: 120000 });
  await nav.getByText("Experimentos").click();
  await button("Configurar limites").click();
  await button("Validar plano").click();
  await button("Confirmar e executar").click();
  await expect(page.getByRole("heading", { name: "Concluída" })).toBeVisible({
    timeout: 120000,
  });
  await expect(page.getByText(/1 de 1 pares/)).toBeVisible();
  await nav.getByText("Histórico").click();
  await page.reload();
  await expect(
    page.locator("summary").filter({ hasText: "Sintético" }).first(),
  ).toBeVisible();
  await page.setViewportSize({ width: 360, height: 800 });
  await page.locator("summary").filter({ hasText: "Campanha" }).first().click();
  expect(
    await page.evaluate(
      () =>
        matchMedia("(prefers-reduced-motion: reduce)").matches &&
        document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await expect(
    main.getByRole("button", { name: "" }).filter({ hasText: /^$/ }),
  ).toHaveCount(0);
  await page.screenshot({
    path: "../.local/web/history-360.png",
    fullPage: true,
  });
  await page.getByRole("link", { name: "Reabrir execução" }).click();
  await expect(page.getByRole("heading", { name: "Concluída" })).toBeVisible();
  expect(problems).toEqual([]);
});
for (const selection of [false, true]) {
  const conditional = process.env.ROTALM_WEB_GRANITE ? test : test.skip;
  conditional("Granite com seleção " + selection, async ({ page, paired }) => {
    test.setTimeout(1800000);
    test.skip(
      !process.env.ROTALM_WEB_GRANITE,
      "Requer snapshot verificado e perfil CPU",
    );
    await page.goto(paired + "/#laboratorio");
    await page.getByLabel("Política").selectOption("lru");
    if (selection) {
      const consent = page.getByLabel(/Autorizo/);
      test.skip(await consent.isDisabled(), "Pendente de paridade integral");
      await consent.check();
    }
    for (const label of ["Python", "E-mail"]) {
      await page.getByRole("button", { name: label }).click();
      const request = page.waitForResponse((r) => r.url().endsWith("/lab"));
      await page.getByRole("button", { name: "Gerar", exact: true }).click();
      const id = (await (await request).json()).run_id;
      await expect(
        page.getByRole("status").filter({ hasText: id.slice(0, 8) }),
      ).toContainText("Concluída", { timeout: 780000 });
      await expect(
        page.locator("[aria-live] pre,[role=status] pre"),
      ).toHaveCount(0);
      if (selection && label === "Python")
        await page.getByLabel(/Autorizo/).check();
    }
  });
}
