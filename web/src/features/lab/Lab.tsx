import { useEffect, useState } from "react";
import { Copy, Play, RotateCcw, Trash2 } from "lucide-react";
import { api, type Capabilities, type LabRequest } from "../../api/client";
import { Progress, useJob, message } from "../../app/jobs";
type Model = "granite-cpu" | "mini";
type Policy = "native" | "lru" | "contextual";
type Saved = {
  request: Omit<LabRequest, "key">;
  output: string;
  log?: string[];
};
const memory = new Map<string, Saved>();
window.addEventListener("rotalm-expired", () => memory.clear());
export function Lab({
  caps,
  mode,
}: {
  caps: Capabilities;
  mode: (s: string) => void;
}) {
  const [initial] = useState(
    () => new URLSearchParams(location.hash.split("?")[1]).get("id") ?? "",
  );
  const job = useJob(initial);
  const [model, set] = useState<Model>("granite-cpu");
  const [policy, choose] = useState<Policy>("native");
  const [approx, consent] = useState(false);
  const [responses, saveResponses] = useState(false);
  const [trace, saveRoutes] = useState(false);
  const [logs, saveLogs] = useState(false);
  const [keep, retain] = useState(false);
  const [examples, load] = useState<Record<string, string>>({});
  const [prompt, edit] = useState("");
  const [output, limit] = useState(16);
  const [slots, capacity] = useState(2);
  const [tokens, count] = useState<number>();
  const [checking, check] = useState(false);
  const [saved, restore] = useState<Saved>();
  const [notice, tell] = useState("");
  const [installed, found] = useState(false);
  const hw = caps.capabilities.observed as {
    torch: string | null;
    inference: boolean;
  };
  const mini = model === "mini",
    native = policy === "native";
  const canRun = !!(
    hw.torch &&
    hw.inference &&
    (mini || (installed && caps.capabilities.cpu_candidate))
  );
  const example = Object.keys(examples).find((k) => examples[k] === prompt);
  const answer = job.text || saved?.output || "";
  const params = job.result?.parameters;
  const locked = job.busy || checking;
  const build = (): Omit<LabRequest, "key"> => ({
    resource: model,
    trace,
    policy,
    capacity: native ? null : slots,
    max_new_tokens: output,
    consent: approx,
    tau: approx ? 0.5 : 1,
    ...(mini ? {} : example ? { example } : { text: prompt }),
  });
  function forget() {
    if (job.id) memory.delete(job.id);
    restore(undefined);
  }
  function reset() {
    forget();
    job.clear();
    edit("");
    count(undefined);
    tell("");
    retain(false);
    saveResponses(false);
    saveRoutes(false);
    saveLogs(false);
    history.replaceState(null, "", "#laboratorio");
  }
  useEffect(() => {
    mode(mini ? "Sintético" : "Modelo real");
  }, [mini, mode]);
  useEffect(() => {
    api
      .examples()
      .then(load)
      .catch((e) => tell(message(e)));
    api
      .resource("models", "granite-cpu")
      .then((v) => found(v.state === "installed"))
      .catch((e) => tell(message(e)));
    if (initial) {
      const item = memory.get(initial);
      if (item) {
        const old = item;
        restore(old);
        retain(!!old.request.text);
        saveResponses(!!old.output);
        saveLogs(!!old.log);
        saveRoutes(!!old.request.trace);
        edit(old.request.text ?? "");
      }
    }
  }, [initial]);
  useEffect(() => {
    if (job.id) history.replaceState(null, "", "#laboratorio?id=" + job.id);
  }, [job.id]);
  useEffect(() => {
    if (!params || job.id !== initial) return;
    set(params.profile === "mini" ? "mini" : "granite-cpu");
    choose((params.policy ?? "native") as Policy);
    capacity(Number(params.capacity ?? 2));
    limit(Number(params.max_new_tokens ?? 16));
    if (params.example && examples[String(params.example)])
      edit(examples[String(params.example)]);
  }, [initial, job.id, params, examples]);
  function run() {
    const request = build();
    restore(undefined);
    tell("");
    consent(false);
    void job.submit(JSON.stringify(request), async (key) => {
      const r = await api.lab({ ...request, key });
      if (keep || responses || logs)
        memory.set(r.run_id, {
          request: { ...request, text: keep ? request.text : undefined },
          output: "",
          log: logs ? [] : undefined,
        });
      return r;
    });
  }
  useEffect(() => {
    const item = memory.get(job.id);
    if (!item) return;
    if (item.log && job.status && item.log.at(-1) !== job.status)
      item.log.push(job.status);
    if (responses && job.result && job.text && !job.gap) item.output = job.text;
  }, [job.status, job.id, job.result, job.text, job.gap, responses]);
  async function measure() {
    tell("");
    check(true);
    try {
      count((await api.count_tokens({ text: prompt, output })).count);
    } catch (e) {
      tell(message(e));
    } finally {
      check(false);
    }
  }
  const valid =
    canRun &&
    !locked &&
    (mini ||
      (!!prompt.trim() &&
        prompt.length <= 65536 &&
        (!tokens || tokens + output <= 512)));
  const previous = job.id && job.result;
  return (
    <div className="stack">
      <div className="columns">
        <section className="panel">
          <h2>Entrada</h2>
          <div className="row">
            <label>
              Modelo
              <select
                disabled={locked}
                value={model}
                onChange={(e) => {
                  set(e.target.value as Model);
                  consent(false);
                  limit(16);
                  capacity(2);
                  count(undefined);
                  job.clear();
                  restore(undefined);
                }}
              >
                <option value="granite-cpu">Granite 3.0 · CPU</option>
                <option value="mini">Miniatura · CPU</option>
              </select>
            </label>
            <label>
              Política
              <select
                disabled={locked}
                value={policy}
                onChange={(e) => {
                  choose(e.target.value as Policy);
                  consent(false);
                }}
              >
                <option value="native">Nativa</option>
                <option value="lru">LRU sob demanda</option>
                <option value="contextual">Contextual</option>
              </select>
            </label>
          </div>
          <p>
            {native
              ? "Referência com todos os pesos residentes."
              : policy === "lru"
                ? "Carrega as matrizes conforme a demanda e descarta as menos recentes."
                : "Antecipa leituras a partir do contexto e do histórico. A preparação inclui calibração."}
          </p>
          {mini ? (
            <p>
              Controle sintético com quatro tokens fixos. A saída mostra apenas
              IDs, sem capacidade linguística.
            </p>
          ) : (
            <>
              <div className="row">
                {[
                  ["email-pt", "E-mail"],
                  ["python-pt", "Python"],
                  ["misto-pt", "Misto"],
                ].map(([id, name]) => (
                  <button
                    disabled={locked || !examples[id]}
                    key={id}
                    onClick={() => {
                      edit(examples[id]);
                      count(undefined);
                    }}
                  >
                    {name}
                  </button>
                ))}
              </div>
              <label>
                Prompt
                <textarea
                  disabled={locked}
                  rows={6}
                  placeholder="Escreva uma solicitação em português…"
                  value={prompt}
                  onChange={(e) => {
                    edit(e.target.value);
                    count(undefined);
                  }}
                />
              </label>
              <div className="row">
                <button
                  onClick={measure}
                  disabled={
                    locked ||
                    !installed ||
                    !hw.inference ||
                    !prompt.trim() ||
                    prompt.length > 65536
                  }
                >
                  {checking ? "Contando…" : "Contar tokens"}
                </button>
                <small>
                  {tokens != null
                    ? tokens + " tokens de entrada"
                    : prompt.length + " caracteres"}{" "}
                  · contexto de 512 tokens
                </small>
              </div>
              {prompt.length > 65536 && (
                <p role="alert">A entrada excede 65.536 caracteres.</p>
              )}
            </>
          )}
          <div className="row">
            <label>
              Limite de saída
              <select
                value={output}
                disabled={locked}
                onChange={(e) => {
                  limit(+e.target.value);
                  count(undefined);
                }}
              >
                {(mini ? [3, 8, 16, 32, 60] : [16, 32, 64, 128, 256]).map(
                  (i) => (
                    <option value={i} key={i}>
                      {i} tokens
                    </option>
                  ),
                )}
              </select>
            </label>
            {!native && (
              <label>
                Vagas por camada
                <select
                  value={slots}
                  disabled={locked}
                  onChange={(e) => capacity(+e.target.value)}
                >
                  {(mini ? [1, 2, 4] : [1, 2, 4, 8, 16, 32]).map((i) => (
                    <option key={i}>{i}</option>
                  ))}
                </select>
              </label>
            )}
          </div>
          {!native && (
            <>
              <label className="tick">
                <input
                  type="checkbox"
                  disabled={locked || !mini}
                  checked={approx}
                  onChange={(e) => consent(e.target.checked)}
                />
                Autorizo seleção experimental por massa (τ = 0,5). A saída pode
                mudar.
              </label>
              {!mini && (
                <small>
                  Seleção restrita à miniatura até validar o modelo real.
                </small>
              )}
            </>
          )}
          <label className="tick">
            <input
              type="checkbox"
              checked={keep}
              disabled={locked}
              onChange={(e) => {
                retain(e.target.checked);
                if (!e.target.checked) {
                  const i = memory.get(job.id);
                  if (i) delete i.request.text;
                }
              }}
            />
            Guardar entrada em memória até recarregar
          </label>
          <label>
            <input
              type="checkbox"
              checked={responses}
              disabled={locked}
              onChange={(e) => {
                saveResponses(e.target.checked);
                const i = memory.get(job.id);
                if (i && !e.target.checked) i.output = "";
              }}
            />
            Guardar resposta em memória até recarregar
          </label>
          <label>
            <input
              type="checkbox"
              checked={logs}
              disabled={locked}
              onChange={(e) => {
                saveLogs(e.target.checked);
                const i = memory.get(job.id);
                if (i && !e.target.checked) delete i.log;
              }}
            />
            Guardar log de estados em memória até recarregar
          </label>
          {logs && <p>{memory.get(job.id)?.log?.join(" → ")}</p>}
          <label>
            <input
              type="checkbox"
              checked={trace}
              disabled={locked}
              onChange={(e) => saveRoutes(e.target.checked)}
            />
            Persistir rotas detalhadas no catálogo local na próxima execução
          </label>
          {!canRun && (
            <p>
              {!hw.torch || !hw.inference
                ? "Perfil de inferência ausente."
                : !installed
                  ? "Prepare o modelo local."
                  : "RAM insuficiente para a referência."}{" "}
              <a href="#recursos">Ver recursos</a>
            </p>
          )}
          <div className="row">
            <button className="primary" disabled={!valid} onClick={run}>
              <Play />
              Gerar
            </button>
            <button disabled={locked} onClick={reset}>
              <Trash2 />
              Limpar
            </button>
          </div>
        </section>
        <section className="panel output">
          <h2>{mini ? "IDs gerados" : "Resposta"}</h2>
          <Progress job={job} />
          {job.gap && (
            <p role="alert">Fluxo incompleto. Parte dos tokens expirou.</p>
          )}
          {answer ? (
            <pre>{answer}</pre>
          ) : (
            <p>
              {job.busy
                ? "Aguardando o primeiro token…"
                : previous
                  ? "Resposta indisponível. O texto privado pode ter expirado."
                  : "A saída aparecerá aqui durante a geração."}
            </p>
          )}
          {job.status === "cancelled" && answer && (
            <strong>Saída parcial</strong>
          )}
          {previous && (
            <small>
              Execução {job.id.slice(0, 8)} · {String(params?.policy)} ·{" "}
              {job.result?.metrics.output_count} tokens · {job.result?.routes}{" "}
              rotas
            </small>
          )}
          <div className="row">
            <button
              disabled={!answer}
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(answer);
                  tell("Saída copiada.");
                } catch {
                  tell("Selecione o texto para copiar.");
                }
              }}
            >
              <Copy />
              Copiar
            </button>
            {previous && (
              <button
                disabled={
                  locked ||
                  (!mini && !params?.example && !saved?.request.text) ||
                  params?.execution === "mass"
                }
                onClick={() => {
                  const old = job.id;
                  const replay = saved?.request;
                  restore(undefined);
                  void job.submit("retry-" + old, (key) =>
                    replay?.text
                      ? api.lab({ ...replay, key })
                      : api.retry(old, { key }),
                  );
                }}
              >
                <RotateCcw />
                Repetir por ID
              </button>
            )}
            {previous && <a href={"#rotas?id=" + job.id}>Inspecionar rotas</a>}
          </div>
          {notice && <p role="status">{notice}</p>}
        </section>
      </div>
    </div>
  );
}
