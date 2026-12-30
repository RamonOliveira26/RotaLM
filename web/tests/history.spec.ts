import { test, expect } from "./fixture";
test("histórico, prévia e restauração", async ({ page, paired }) => {
  await page.getByRole("button", { name: "Testar demonstração" }).click();
  await expect(page.getByText("3 acertos em 8 pedidos")).toBeVisible({
    timeout: 70000,
  });
  await page.goto(paired + "/#historico");
  await page.reload();
  await page.locator("summary").filter({ hasText: "lru" }).first().click();
  const review = () =>
    page.getByRole("button", { name: "Revisar arquivo" }).first();
  await review().click();
  const confirm = page.getByLabel("Confirmação exata");
  await expect(page.getByText("Mover para lixeira")).toBeDisabled();
  const cmd = await page.locator("fieldset code").first().innerText();
  await confirm.fill(cmd);
  await page.getByText("Mover para lixeira").click();
  await expect(page.getByText(/Na lixeira/).first()).toBeVisible();
  await review().click();
  await confirm.fill(cmd.replace("trash", "restore"));
  await page.getByRole("button", { name: "Restaurar" }).click();
  await expect(page.locator("fieldset")).toHaveCount(0);
  await expect(page.getByText(/Na lixeira/)).toHaveCount(0);
  expect(
    await page.evaluate(() => sessionStorage.length + localStorage.length),
  ).toBe(0);
});
