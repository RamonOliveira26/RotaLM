import { test, expect } from "./fixture";
test("controle sem inferência e prompt longo", async ({ page, paired }) => {
  await page.goto(paired + "/#laboratorio");
  await page.getByRole("button", { name: "Python" }).click();
  await expect(page.getByLabel("Prompt")).toHaveValue(/unicos/);
  await page.getByLabel("Prompt").fill("x".repeat(65537));
  await expect(page.getByRole("alert")).toContainText("65.536");
  await expect(
    page.getByRole("button", { name: "Gerar", exact: true }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "Limpar" }).click();
  await expect(page.getByLabel("Prompt")).toHaveValue("");
  await page.getByLabel("Modelo").selectOption("mini");
  await page.getByLabel("Política").selectOption("lru");
  await expect(page.getByLabel(/Autorizo/)).not.toBeChecked();
  await expect(page.getByText(/sem capacidade linguística/)).toBeVisible();
});
test("fluxo tardio, reconexão, cancelamento e privacidade", async ({
  page,
  paired,
}) => {
  const run = "f".repeat(32);
  await page.route("**/api/v1/capabilities", async (r) => {
    const data = await (await r.fetch()).json();
    data.capabilities.cpu_candidate = true;
    Object.assign(data.capabilities.observed, {
      torch: "teste",
      inference: true,
    });
    await r.fulfill({ json: data });
  });
  await page.route("**/api/v1/resources/models/granite-cpu", (r) =>
    r.fulfill({ json: { state: "installed" } }),
  );
  await page.route("**/api/v1/lab", (r) =>
    r.fulfill({ status: 202, json: { run_id: run } }),
  );
  await page.route("**/runs/" + run, (r) =>
    r.fulfill({ json: { status: "running" } }),
  );
  let tries = 0;
  let cancel = false;
  await page.route("**/runs/" + run + "/cancel", async (r) => {
    cancel = true;
    await r.fulfill({ json: { status: "cancel_requested" } });
  });
  await page.route("**/runs/" + run + "/events", async (r) => {
    tries++;
    if (tries === 1) return r.abort();
    const event = (seq: number, type: string, data: object) =>
      "event: " +
      type +
      "\ndata: " +
      JSON.stringify({ type, seq, run_id: run, data }) +
      "\n\n";
    await r.fulfill({
      contentType: "text/event-stream",
      body: cancel
        ? event(2, "end", { status: "cancelled" })
        : event(1, "token", { text: "<script>test()</script>" }),
    });
  });
  await page.goto(paired + "/#laboratorio");
  await page.reload();
  await page.getByLabel("Prompt").fill("controle de teste");
  await expect(
    page.getByRole("button", { name: "Gerar", exact: true }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "Gerar", exact: true }).click();
  await expect(page.getByText("Aguardando o primeiro token…")).toBeVisible();
  await expect(page.locator("pre")).toHaveText("<script>test()</script>");
  await expect(page.locator("pre script")).toHaveCount(0);
  await page.getByRole("button", { name: "Cancelar" }).click();
  await expect(page.getByText("Saída parcial")).toBeVisible();
  expect(tries).toBeGreaterThan(1);
  expect(await page.evaluate(() => sessionStorage.length)).toBe(0);
  await page.route("**/runs/" + run + "/events", (r) =>
    r.fulfill({
      contentType: "text/event-stream",
      body:
        "event: end\ndata: " +
        JSON.stringify({
          type: "end",
          seq: 1,
          run_id: run,
          data: { status: "succeeded" },
        }) +
        "\n\n",
    }),
  );
  await page.route("**/runs/" + run + "/summary", (r) =>
    r.fulfill({
      json: {
        parameters: { policy: "native", profile: "granite-cpu" },
        metrics: {},
        routes: 0,
      },
    }),
  );
  await page.reload();
  await expect(page.getByText(/Resposta indisponível/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Repetir por ID" }),
  ).toBeDisabled();
});
