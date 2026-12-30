import { useState, useEffect } from "react";
import { api, type Study, type Progress } from "../../api/client";
import { message, sourceLabel, statusLabel, bytes } from "../../app/jobs";
type Preview = {
  sha256: string;
  blocked: string[];
  plan: {
    runs: number;
    projected_ms: number | null;
    projected_bytes: number | null;
    model: string;
    primary: string;
    study: Study;
    pairs: { case: string; order: string }[];
  };
};
const levels = ["Dados e variantes", "Limites", "Revisão"];
const initial: Study = {
  cases: ["email-pt"],
  families: ["email"],
  cache: ["cold"],
  settings: {
    source: "synthetic",
    policy: "contextual",
    mode: "simulation",
    paired_with: "lru",
    capacity: 2,
    repetitions: 1,
    seed: 42,
  },
  runs_limit: 100,
  duration_limit_s: 3600,
  disk_limit_bytes: 268435456,
  quality_margin: 2,
};
export function Studies({ mode }: { mode: (s: string) => void }) {
  const [study, set] = useState<Study>(initial);
  const [step, go] = useState(0);
  const [preview, show] = useState<Preview>();
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const [id, open] = useState(
    new URLSearchParams(location.hash.split("?")[1]).get("id") ?? "",
  );
  const [view, track] = useState<Progress>();
  const [history, list] = useState<Progress[]>([]);
  const [refresh, reload] = useState(0);
  const [key, change] = useState(() => crypto.randomUUID());
  const s = study.settings;
  const sim = s.mode === "simulation",
    real = s.source === "live_model";
  const total =
    (study.cases?.length ?? 0) *
    (study.cache?.length ?? 0) *
    (s.repetitions ?? 1) *
    2;
  const invalid =
    total < 2 ||
    total > (study.runs_limit ?? 0) ||
    !Number.isInteger(total) ||
    !Number.isInteger(s.repetitions) ||
    !Number.isInteger(s.seed) ||
    Number(s.seed) < 0 ||
    Number(s.capacity) < 1 ||
    Number(s.capacity) > (real ? 32 : 4);
  const finished =
    view &&
    ["cancelled", "succeeded", "interrupted", "blocked", "failed"].includes(
      view.status,
    );
  useEffect(() => {
    mode(sourceLabel[view?.study.settings.source ?? s.source ?? "synthetic"]);
  }, [view, s.source, mode]);
  useEffect(() => {
    let active = true;
    api
      .runs({ operation: "campaign", limit: 8 })
      .then(({ items }) =>
        Promise.all(items.map((r) => api.campaign_progress(r.run_id))),
      )
      .then((v) => {
        if (active) list(v);
      })
      .catch((e) => fail(message(e)));
    return () => {
      active = false;
    };
  }, [refresh, id, finished]);
  useEffect(() => {
    if (!id) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const p = await api.campaign_progress(id);
        if (!active) return;
        track(p);
        if (
          [
            "queued",
            "preparing",
            "running",
            "finalizing",
            "cancel_requested",
          ].includes(p.status)
        )
          timer = setTimeout(poll, 2200);
      } catch (e) {
        if (active) fail(message(e));
      }
    };
    void poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [id, refresh]);
  function edit(update: Partial<Study>) {
    set({ ...study, ...update });
    show(undefined);
    fail("");
    change(crypto.randomUUID());
  }
  function settings(update: Partial<Study["settings"]>) {
    edit({ settings: { ...s, ...update } });
  }
  function source(kind: string) {
    const model = kind === "real",
      manual = kind === "manual";
    edit({
      settings: {
        ...s,
        capacity: 2,
        layers: manual ? 1 : model ? 24 : 2,
        experts: model ? 32 : 4,
        top_k: model ? 8 : 2,
        source: model ? "live_model" : "synthetic",
        mode: manual ? "simulation" : "instrumented",
        policy: "contextual",
        execution: "full",
        experimental: false,
        tau: 1,
      },
      memory_limit_bytes: (model ? 8 : 1) * 2 ** 30,
    });
  }
  async function review() {
    wait(true);
    fail("");
    try {
      const p = (await api.plan(study)) as Preview;
      if (p.plan.runs !== total) throw Error();
      show(p);
      go(2);
    } catch {
      fail(
        "Plano inválido. Revise a capacidade, os casos e o limite de execuções, tempo ou disco.",
      );
    } finally {
      wait(false);
    }
  }
  async function launch() {
    if (!preview || busy) return;
    wait(true);
    try {
      const created = await api.launch({
        key,
        sha256: preview.sha256,
        study: preview.plan.study,
      });
      open(created.run_id);
      historyUrl(created.run_id);
    } catch (e) {
      fail(message(e));
      show(undefined);
      go(1);
    } finally {
      wait(false);
    }
  }
  function historyUrl(v: string) {
    window.history.replaceState(
      null,
      "",
      "#experimentos" + (v ? "?id=" + v : ""),
    );
  }
  function duplicate(plan: Study) {
    open("");
    track(undefined);
    historyUrl("");
    set(plan);
    change(crypto.randomUUID());
    go(0);
    show(undefined);
    fail("");
  }
  return (
    <div className="stack">
      {error && (
        <div role="alert">
          {error}{" "}
          {id && (
            <button
              onClick={() => {
                fail("");
                reload(refresh + 1);
              }}
            >
              Recarregar
            </button>
          )}
        </div>
      )}
      {!id ? (
        <section className="panel">
          <h2>Novo estudo piloto</h2>
          <ol className="steps">
            {levels.map((v, i) => (
              <li key={i} aria-current={step === i ? "step" : undefined}>
                {i + 1}. {v}
              </li>
            ))}
          </ol>
          <strong>
            {total} execuções · {total / 2} pares · controle LRU
          </strong>
          {step === 0 && (
            <>
              <div className="row">
                <label>
                  Fonte
                  <select
                    value={sim ? "manual" : real ? "real" : "mini"}
                    onChange={(e) => source(e.target.value)}
                  >
                    <option value="manual">Simulação manual</option>
                    <option value="mini">Miniatura CPU</option>
                    <option value="real">Granite CPU</option>
                  </select>
                </label>
                <label>
                  Casos
                  <select
                    value={
                      study.cases?.length === 2 ? "both" : study.cases?.[0]
                    }
                    onChange={(e) => {
                      const cases =
                        e.target.value === "both"
                          ? ["email-pt", "python-pt"]
                          : [e.target.value];
                      edit({
                        cases,
                        families: cases.map((v) => v.split("-")[0]),
                      });
                    }}
                  >
                    <option value="email-pt">E-mail</option>
                    <option value="python-pt">Python</option>
                    <option value="both">E-mail e Python</option>
                  </select>
                </label>
                <label>
                  Estado inicial
                  <select
                    value={
                      study.cache?.length === 2 ? "both" : study.cache?.[0]
                    }
                    onChange={(e) =>
                      edit({
                        cache:
                          e.target.value === "both"
                            ? ["cold", "warm"]
                            : e.target.value === "warm"
                              ? ["warm"]
                              : ["cold"],
                      })
                    }
                  >
                    <option value="cold">Frio</option>
                    <option value="warm">Aquecido</option>
                    <option value="both">Ambos em separado</option>
                  </select>
                </label>
              </div>
              <p>
                Tratamento com antecipação contextual. Janela de previsão de um
                passo. A simulação usa sequências fixas e uma previsão por caso,
                com informação privilegiada. Resultados apenas diagnósticos.
              </p>
              {!sim && !real && (
                <label className="tick">
                  <input
                    type="checkbox"
                    checked={!!s.experimental}
                    onChange={(e) =>
                      settings(
                        e.target.checked
                          ? {
                              experimental: true,
                              execution: "mass",
                              policy: "lru",
                              tau: 0.5,
                            }
                          : {
                              experimental: false,
                              execution: "full",
                              policy: "contextual",
                              tau: 1,
                            },
                      )
                    }
                  />
                  Substituir antecipação por seleção experimental de massa 0,5.
                  A saída pode mudar.
                </label>
              )}
              <div className="row">
                <label>
                  Vagas por camada
                  <input
                    type="number"
                    min={1}
                    max={real ? 32 : 4}
                    value={s.capacity ?? 0}
                    onChange={(e) => settings({ capacity: +e.target.value })}
                  />
                </label>
                <label>
                  Repetições
                  <input
                    type="number"
                    min={1}
                    value={s.repetitions}
                    onChange={(e) => settings({ repetitions: +e.target.value })}
                  />
                </label>
                <label>
                  Semente
                  <input
                    type="number"
                    min={0}
                    value={s.seed}
                    onChange={(e) => settings({ seed: +e.target.value })}
                  />
                </label>
              </div>
              {invalid && (
                <p role="alert">
                  Ajuste vagas, semente ou repetições. A grade deve ter entre 2
                  e {study.runs_limit} execuções.
                </p>
              )}
              <button disabled={invalid} onClick={() => go(1)}>
                Configurar limites
              </button>
            </>
          )}
          {step === 1 && (
            <>
              <div className="row">
                <label>
                  Máximo de execuções
                  <input
                    type="number"
                    min={total}
                    max={2000}
                    value={study.runs_limit}
                    onChange={(e) => edit({ runs_limit: +e.target.value })}
                  />
                </label>
                <label>
                  Tempo (s)
                  <input
                    type="number"
                    min={1}
                    value={study.duration_limit_s}
                    onChange={(e) =>
                      edit({ duration_limit_s: +e.target.value })
                    }
                  />
                </label>
                <label>
                  Disco (MiB)
                  <input
                    type="number"
                    min={1}
                    value={Number(study.disk_limit_bytes) / 2 ** 20}
                    onChange={(e) =>
                      edit({ disk_limit_bytes: +e.target.value * 2 ** 20 })
                    }
                  />
                </label>
                <label>
                  Margem de qualidade (p.p.)
                  <input
                    type="number"
                    min={0.1}
                    max={100}
                    step=".1"
                    value={study.quality_margin}
                    onChange={(e) => edit({ quality_margin: +e.target.value })}
                  />
                </label>
              </div>
              <p>
                Estimativas opcionais por execução. Use medições de um piloto
                anterior com a mesma configuração.
              </p>
              <div className="row">
                <label>
                  Duração anterior (ms)
                  <input
                    type="number"
                    min={1}
                    value={study.prior_time_ms ?? ""}
                    onChange={(e) =>
                      edit({ prior_time_ms: +e.target.value || null })
                    }
                  />
                </label>
                <label>
                  Espaço anterior (bytes)
                  <input
                    type="number"
                    min={1}
                    value={study.prior_bytes ?? ""}
                    onChange={(e) =>
                      edit({ prior_bytes: +e.target.value || null })
                    }
                  />
                </label>
              </div>
              {invalid && (
                <p role="alert">
                  Aumente o máximo de execuções para {total} ou reduza a grade.
                </p>
              )}
              <div className="row">
                <button disabled={busy} onClick={() => go(0)}>
                  Voltar
                </button>
                <button
                  disabled={busy || invalid}
                  className="primary"
                  onClick={review}
                >
                  Validar plano
                </button>
              </div>
            </>
          )}
          {preview && step === 2 && (
            <>
              <p>
                O conjunto reservado fica fechado. Piloto com{" "}
                {preview.plan.model}, {s.capacity} vagas e semente {s.seed}.
                Ordem inicial {preview.plan.pairs[0].order}.
              </p>
              <p>
                Estimativa pelo histórico informado ·{" "}
                {preview.plan.projected_ms
                  ? preview.plan.projected_ms + " ms"
                  : "tempo desconhecido"}{" "}
                ·{" "}
                {preview.plan.projected_bytes
                  ? bytes(preview.plan.projected_bytes)
                  : "disco desconhecido"}
                .
              </p>
              <p>Identidade do plano</p>
              <code>{preview.sha256}</code>
              {!!preview.blocked.length && (
                <p role="alert">
                  Recursos insuficientes · {preview.blocked.join(", ")}
                </p>
              )}
              <div className="row">
                <button disabled={busy} onClick={() => go(1)}>
                  Rever limites
                </button>
                <button
                  className="primary"
                  disabled={busy || !!preview.blocked.length}
                  onClick={launch}
                >
                  Confirmar e executar
                </button>
              </div>
            </>
          )}
        </section>
      ) : view ? (
        <section className="panel">
          <h2>{statusLabel[view.status]}</h2>
          <code>{view.sha256}</code>
          <progress
            aria-label="Pares completos"
            value={view.completed}
            max={view.pairs}
          />
          <p>
            {view.completed} de {view.pairs} pares · {view.failures} falhas ·{" "}
            {view.ahead} trabalhos à frente
          </p>
          <div className="row">
            {!finished && (
              <button
                onClick={() => api.cancel(id).catch((e) => fail(message(e)))}
              >
                Cancelar campanha
              </button>
            )}
            {finished && view.status === "succeeded" && (
              <a href={"#comparacoes?campaign=" + id}>Ver comparação</a>
            )}
            <button
              onClick={() =>
                duplicate({
                  ...view.study,
                  settings: {
                    ...view.study.settings,
                    experimental: false,
                    execution: "full",
                    tau: 1,
                    policy: "contextual",
                  },
                })
              }
            >
              Duplicar estudo
            </button>
          </div>
        </section>
      ) : (
        <p>Consultando a fila…</p>
      )}
      <section className="panel">
        <h2>Campanhas recentes</h2>
        {!history.length && <p>Ainda não há campanhas nesta máquina.</p>}
        {history.map((r) => (
          <a href={"#experimentos?id=" + r.run_id} key={r.run_id}>
            {r.run_id.slice(0, 8)} · {statusLabel[r.status]} · {r.pairs} pares
          </a>
        ))}
        {id && <button onClick={() => duplicate(initial)}>Novo estudo</button>}
      </section>
    </div>
  );
}
