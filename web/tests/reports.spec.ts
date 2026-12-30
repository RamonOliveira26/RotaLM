import { test, expect } from "./fixture";
test("baixar e verificar no mesmo serviço", async ({ page, paired }) => {
  await page.getByRole("button", { name: "Testar demonstração" }).click();
  await expect(page.getByText("3 acertos em 8 pedidos")).toBeVisible({
    timeout: 70000,
  });
  await page.goto(paired + "/#historico");
  await page.locator("summary").first().click();
  await page.getByRole("link", { name: "Exportar execução" }).click();
  const file = page.waitForEvent("download");
  await page.getByRole("button", { name: "Baixar ZIP" }).click();
  const zip = await file;
  await page.getByLabel("Pacote ZIP").setInputFiles(await zip.path());
  await expect(page.getByText(/Integridade confirmada/)).toBeVisible();
  await page
    .getByLabel("Pacote ZIP")
    .setInputFiles({
      name: zip.suggestedFilename(),
      mimeType: "application/zip",
      buffer: Buffer.from("bad"),
    });
  await expect(page.getByRole("alert")).toContainText("falhou");
});
test("revisão sem política", async ({ page, paired }) => {
  const id = "c".repeat(32);
  await page.route("**/reviews/" + id, (r) =>
    r.fulfill({
      json: ["R1", "R2"].map((id) => ({
        id,
        prompt: "Resuma",
        answer: "<b>Teste</b>",
        rubric: "Pontue",
      })),
    }),
  );
  await page.goto(paired + "/#relatorios");
  await page.getByLabel("ID de revisão").fill(id);
  await page.getByText("Abrir rubrica").click();
  await expect(page.getByText("Salvar avaliações")).toBeDisabled();
  await expect(page.getByText("<b>Teste</b>")).toHaveCount(2);
  await expect(page.getByText(/LRU|contextual/)).toHaveCount(0);
});
