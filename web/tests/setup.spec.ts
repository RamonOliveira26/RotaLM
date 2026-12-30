import { test, expect } from "./fixture";
test("demonstração e importação em estado limpo", async ({ page, paired }) => {
  let calls = 0;
  page.on("request", (r) => {
    if (r.url() === paired + "/api/v1/runs" && r.method() === "POST") calls++;
  });
  await page.getByRole("button", { name: "Testar demonstração" }).dblclick();
  await expect(page.getByText("3 acertos em 8 pedidos")).toBeVisible({
    timeout: 70000,
  });
  expect(calls).toBe(1);
  await page.screenshot({ path: "../.local/web/demo.png", fullPage: true });
  await page.getByRole("link", { name: /Importar registros/ }).click();
  await expect(page.getByText("Indisponível", { exact: true })).toBeVisible();
  const file = page.getByLabel("Arquivo JSONL");
  await file.setInputFiles({
    name: "a.jsonl",
    mimeType: "text/plain",
    buffer: Buffer.from('{"source":'),
  });
  await page.getByRole("button", { name: "Importar arquivo" }).click();
  await expect(page.getByRole("alert")).toContainText("inválido");
  await file.setInputFiles("../examples/public/manual.jsonl");
  await page.getByRole("button", { name: "Importar arquivo" }).click();
  await expect(
    page.getByRole("heading", { name: "Replay local" }),
  ).toBeVisible();
  await expect(page.getByText(/4 registros de rota/)).toBeVisible();
});
test("preparo duplicado, perda de rede e recuperação", async ({
  page,
  paired,
}) => {
  let calls = 0;
  await page.route("**/api/v1/models", async (route) => {
    const res = await route.fetch();
    const data = await res.json();
    data.items.find((i: { id: string }) => i.id === "granite-cpu").state =
      "installed";
    await route.fulfill({ json: data });
  });
  await page.route("**/api/v1/prepare", async (route) => {
    calls++;
    await new Promise((done) => setTimeout(done, 400));
    await route.abort();
  });
  await page.goto(paired + "/#recursos");
  const button = page.getByRole("button", { name: "Verificar arquivos" });
  await button.dblclick();
  await expect(page.getByRole("alert")).toContainText("Sem conexão");
  expect(calls).toBe(1);
  await expect(button).toBeEnabled();
  await page.getByText(/Já tenho os arquivos/).click();
  await expect(page.getByText(/rotalm model prepare/).first()).toBeVisible();
});
