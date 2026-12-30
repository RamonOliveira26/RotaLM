import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowUpRight,
  Play,
  Download,
  Clipboard,
  Database,
  Boxes,
  History,
} from "lucide-react";
import {
  api,
  type Resource,
  type Capabilities,
  type Status,
} from "../../api/client";
import {
  bytes,
  Progress,
  useJob,
  sourceLabel,
  message,
  type Job,
} from "../../app/jobs";
type Props = { caps: Capabilities; mode: (value: string) => void };
export function Setup({
  caps,
  mode,
  home,
  diagram,
}: { home: boolean; diagram: ReactNode } & Props) {
  const [items, set] = useState<Resource[]>([]);
  const [error, fail] = useState("");
  const [prev, prior] = useState<Status>();
  const [copy, copied] = useState("");
  const [layer, layers] = useState(1),
    [count, experts] = useState(4);
  const [chosen, select] = useState<File>();
  const job = useJob();
  const hw = caps.capabilities.observed as {
    cpu: string;
    ram_free: number;
    disk_free: number;
    threads: number;
    torch: string | null;
    inference: boolean;
    cuda_free: number | null;
  };
  const ram = (
    caps.capabilities.estimated_granite_fp32_bytes as { total: number }
  ).total;
  async function load() {
    fail("");
    try {
      const [m, d, recent] = await Promise.all([
        api.list_models(),
        api.list_datasets(),
        api.runs({ state: "succeeded" }),
      ]);
      set([...m.items, ...d.items].filter((i) => i.size));
      prior(
        recent.items.find((r) => r.op !== "prepare" && r.op !== "campaign"),
      );
    } catch (err) {
      fail(message(err));
    }
  }
  useEffect(() => {
    if (location.hash.endsWith("?importar"))
      document.getElementById("importar")?.scrollIntoView();
  }, []);
  useEffect(() => {
    if (job.status) window.scrollTo(0, 0);
  }, [job.status]);
  useEffect(() => {
    void load();
  }, [job.result]);
  useEffect(() => {
    mode(sourceLabel[String(job.result?.parameters.source)] ?? "Sintético");
  }, [job.result, mode]);
  function prepare(r: Resource) {
    if (
      r.state !== "installed" &&
      !confirm(
        "Baixar " +
          bytes(r.size!) +
          " de Hugging Face para o armazenamento local?",
      )
    )
      return;
    void job.submit("prepare:" + r.id, async (key) => ({
      run_id: (await api.prepare({ key, resource: r.id })).run_id,
    }));
  }
  async function upload() {
    if (!chosen) return;
    if (chosen.size > 524288) {
      job.fail("Limite de 512 KiB. Use a CLI para arquivos maiores.");
      return;
    }
    try {
      const rows = (await chosen.text())
        .trim()
        .split(/\r?\n/)
        .map((row) => JSON.parse(row));
      await job.submit("import", async () => ({
        run_id: (await api.import_rows({ layers: layer, experts: count, rows }))
          .run_id,
      }));
    } catch {
      job.fail("Arquivo JSONL inválido. Confira as linhas.");
    }
  }
  const model = items.find((r) => r.id === "granite-cpu");
  const commands = [
    'rotalm model prepare --local "C:\\Modelos\\Granite"',
    'rotalm model prepare --local "$HOME/modelos/granite"',
    "rotalm catalog --register-e1 e1-sage-a1.5.parquet",
  ];
  return (
    <div className="stack">
      {home && (
        <section className="hero">
          <div>
            <span className="eyebrow">Simulação · 1 camada</span>
            <h2>
              Explore as rotas
              <br />
              dos especialistas
            </h2>
            <p>
              Veja como quatro grupos de pedidos ocupam o cache e quando uma
              matriz precisa ser carregada.
            </p>
            <button
              className="light"
              disabled={job.busy}
              onClick={() => job.submit("manual", (key) => api.submit({ key }))}
            >
              <Play />
              Testar demonstração
            </button>
          </div>
          {diagram}
        </section>
      )}
      <Progress job={job} />
      {job.result && <Outcome job={job} />}
      {error && (
        <div role="alert">
          {error} <button onClick={load}>Recarregar</button>
        </div>
      )}
      {home ? (
        <div className="panel choices">
          <h2>Próximos passos</h2>
          <a href="#recursos">
            <Boxes />
            <span>
              Preparar modelo
              <small>
                {model?.state === "installed"
                  ? "Arquivos presentes · verificar integridade"
                  : model
                    ? "Granite em CPU · " + bytes(model.size!) + " para baixar"
                    : "Consultar o catálogo local"}
              </small>
            </span>
            <ArrowUpRight />
          </a>
          <a href="#recursos?importar">
            <Database />
            <span>
              Importar registros
              <small>Arquivo de rotas JSONL ou base pública do Sage</small>
            </span>
            <ArrowUpRight />
          </a>
          <a href={prev ? "#rotas?id=" + prev.run_id : "#experimentos"}>
            <History />
            <span>
              Reabrir experimento
              <small>
                {prev
                  ? "Última execução · " + prev.run_id.slice(0, 8)
                  : "Ainda sem resultados. Conheça os experimentos."}
              </small>
            </span>
            <ArrowUpRight />
          </a>
        </div>
      ) : (
        <>
          <section className="panel">
            <h2>Ambiente local</h2>
            <dl className="stats">
              {[
                ["RAM disponível", bytes(hw.ram_free)],
                ["Disco livre", bytes(hw.disk_free)],
                ["CPU", hw.threads + " threads"],
                [
                  "CUDA",
                  hw.cuda_free === null ? "Indisponível" : bytes(hw.cuda_free),
                ],
              ].map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
            <p>
              {hw.torch && hw.inference
                ? "PyTorch " + hw.torch + " disponível."
                : "Instale o perfil CPU para a miniatura e o Granite."}{" "}
              A referência Granite em FP32 requer cerca de {bytes(ram)} de RAM.
              A demonstração manual funciona offline.
            </p>
          </section>
          <section className="panel">
            <h2>Recursos cadastrados</h2>
            {items.map((r) => (
              <div className="resource" key={r.id}>
                <div>
                  <h3>
                    {r.kind === "models"
                      ? "Granite 3.0 · Modelo real"
                      : "Sage E1 · Replay público"}
                  </h3>
                  <p>
                    {r.state === "installed"
                      ? "Arquivos locais · verifique a integridade"
                      : "Requer rede para baixar"}{" "}
                    · {bytes(r.size!)}
                  </p>
                  <small>
                    Revisão <code>{r.revision}</code>
                  </small>
                </div>
                <div className="row">
                  <button disabled={job.busy} onClick={() => prepare(r)}>
                    <Download />
                    {r.state === "installed"
                      ? "Verificar arquivos"
                      : r.kind === "models"
                        ? "Preparar modelo"
                        : "Preparar E1"}
                  </button>
                  {r.state === "installed" && r.kind === "datasets" && (
                    <button
                      disabled={job.busy}
                      onClick={() => {
                        mode("Replay público");
                        void job.submit("sage", (key) =>
                          api.submit({ key, resource: "sage-e1" }),
                        );
                      }}
                    >
                      Executar replay
                    </button>
                  )}
                </div>
              </div>
            ))}
            <details>
              <summary>Já tenho os arquivos no Windows ou Linux</summary>
              <p>
                Execute o comando com o caminho da sua cópia e recarregue o
                catálogo.
              </p>
              {commands.map((cmd) => (
                <div key={cmd} className="row">
                  <code>{cmd}</code>
                  <button
                    onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(cmd);
                        copied(cmd);
                      } catch {
                        fail("Selecione o comando e copie manualmente.");
                      }
                    }}
                  >
                    <Clipboard />
                    {cmd === copy ? "Copiado" : "Copiar"}
                  </button>
                </div>
              ))}
              <button onClick={load}>Recarregar catálogo</button>
            </details>
          </section>
          <section className="panel" id="importar">
            <h2>Importar registros</h2>
            <p>
              Uma requisição por arquivo JSONL com pesos, até 1.024 linhas e 512
              KiB. Envie somente rotas autorizadas. O arquivo de exemplo usa uma
              camada e quatro especialistas.
            </p>
            <label>
              Arquivo JSONL
              <input
                type="file"
                accept=".jsonl"
                onChange={(e) => select(e.target.files?.[0])}
              />
            </label>
            <div className="row">
              <label>
                Camadas
                <input
                  type="number"
                  min={1}
                  max={256}
                  value={layer}
                  onChange={(e) => layers(+e.target.value)}
                />
              </label>
              <label>
                Especialistas
                <input
                  type="number"
                  min={1}
                  max={4096}
                  value={count}
                  onChange={(e) => experts(+e.target.value)}
                />
              </label>
              <button
                className="primary"
                disabled={!chosen || job.busy}
                onClick={upload}
              >
                Importar arquivo
              </button>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
function Outcome({ job }: { job: Job }) {
  const summary = job.result!;
  const m = summary.metrics;
  return (
    <section className="panel">
      <h2>
        {sourceLabel[String(summary.parameters.source)] ??
          "Arquivos verificados"}
      </h2>
      {m.demands != null && (
        <p>
          {m.hits != null && (
            <>
              {" "}
              <strong>
                {m.hits} acertos em {m.demands} pedidos
              </strong>{" "}
              · {m.loads} carregamentos simulados.{" "}
            </>
          )}
          {summary.routes} registros de rota.
        </p>
      )}
      {summary.routes > 0 && (
        <a href={"#rotas?id=" + job.id}>Inspecionar rotas</a>
      )}
    </section>
  );
}
