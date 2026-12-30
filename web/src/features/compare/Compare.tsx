import { useState, useEffect } from "react";
import { ArrowRightLeft, Play } from "lucide-react";
import {
  api,
  type Summary,
  type Status,
  type Comparison,
  type Effects,
} from "../../api/client";
import { message, sourceLabel } from "../../app/jobs";

const rows: [string, string, string, number, boolean][] = [
  ["ttft_ns", "TTFT do serviço", "ms", 1e6, false],
  ["engine_ttft_ns", "Primeiro token do motor", "ms", 1e6, false],
  ["tpot_ns", "Tempo por token", "ms", 1e6, false],
  ["latency_ns", "Latência do motor", "ms", 1e6, false],
  ["peak_bytes", "Pico do processo", "MiB", 2 ** 20, false],
  ["read_bytes", "Leituras lógicas", "B", 1, false],
  ["hits", "Acertos", "pedidos", 1, true],
  ["loads", "Carregamentos", "cargas", 1, false],
  ["executed_pairs", "Trabalho executado", "pares", 1, false],
  ["quality", "Qualidade", "pontos", 1, true],
  ["decision_ns", "Previsão", "ms", 1e6, false],
  ["copy_ns", "Cópias antecipadas", "ms", 1e6, false],
  ["wait_ns", "Espera por cópia", "ms", 1e6, false],
  ["overlap_ns", "Cópia e cálculo simultâneos", "ms", 1e6, true],
];
const fmt = (n: number | null | undefined, d = 1) =>
  n == null
    ? "—"
    : new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 4 }).format(
        n / d,
      );
function Output({ side, data }: { side: string; data: Summary }) {
  const saved = JSON.parse(
    sessionStorage.getItem("rotalm:" + data.run_id) ?? "null",
  );
  return (
    <section className="panel">
      <h2>
        {side} · {String(data.parameters.policy ?? "Sem política")}
      </h2>
      <small>
        {sourceLabel[String(data.parameters.source)]} ·{" "}
        {String(data.parameters.profile ?? "Sem modelo")} ·{" "}
        {data.run_id.slice(0, 8)}
      </small>
      {saved?.output ? (
        <pre>{saved.output}</pre>
      ) : (
        <p>
          {data.parameters.mode === "simulation"
            ? "Simulação sem texto gerado."
            : "Texto indisponível nesta aba."}
        </p>
      )}
      {data.parameters.stop === "length" && (
        <strong>Limite de saída atingido</strong>
      )}
      <a href={"#rotas?id=" + data.run_id}>Ver rotas de {side}</a>
    </section>
  );
}
function Costs({ data }: { data: Comparison }) {
  const a = data.left.metrics,
    b = data.right.metrics;
  const issues = data.incompatible;
  const available =
    !issues.length && a.latency_ns != null && b.latency_ns != null;
  const extra = (b.decision_ns ?? 0) - (a.decision_ns ?? 0);
  const net = available ? Number(a.latency_ns) - Number(b.latency_ns) : 0;
  const canExplain =
    available &&
    b.decision_ns != null &&
    data.right.parameters.policy === "contextual" &&
    data.left.parameters.policy === "lru";
  return (
    <>
      <div className="columns">
        <Output side="A" data={data.left} />
        <Output side="B" data={data.right} />
      </div>
      <section className="panel">
        <h2>Custo por execução</h2>
        {issues.length ? (
          <p role="alert">
            Comparação apenas descritiva. Condições incompatíveis ·{" "}
            {issues.join(", ")}.
          </p>
        ) : (
          <p>
            Um par concluído · 0 falhas neste par. Diferença B − A. Percentual
            relativo a A, omitido se A for zero. As setas indicam a direção
            favorável.
          </p>
        )}
        <div className="scroller costs">
          <table>
            <thead>
              <tr>
                {["Medida", "A", "B", "B − A", "Δ % de A"].map((t) => (
                  <th key={t}>{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(([k, title, unit, d, higher]) => (
                <tr key={k}>
                  <th scope="row">
                    {title} ({unit}) {higher ? "↑" : "↓"}
                  </th>
                  <td title={data.left.missing[k]}>{fmt(a[k], d)}</td>
                  <td title={data.right.missing[k]}>{fmt(b[k], d)}</td>
                  <td>{fmt(data.differences[k]?.delta, d)}</td>
                  <td>{fmt(data.differences[k]?.percent)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <small>
          Travessão indica custo ausente ou contraste indisponível. Espera,
          previsão e cópia podem coincidir. A sobreposição já está na latência.
          Acertos isolados não medem velocidade.
        </small>
        {canExplain ? (
          <p>
            A previsão levou {fmt(extra, 1e6)} ms.{" "}
            {net < 0
              ? "O controle terminou antes. A economia nas demais etapas não compensou a previsão."
              : net > 0
                ? "B terminou antes, já incluindo a previsão."
                : "Não houve economia líquida."}{" "}
            Diferença líquida a favor de B · {fmt(net, 1e6)} ms.
          </p>
        ) : (
          <p>Sem medições compatíveis para isolar o custo da previsão.</p>
        )}
      </section>
    </>
  );
}
function Gain({ row }: { row: Effects }) {
  const range = row.interval;
  const span = Math.max(
    1,
    Math.abs(row.gain ?? 0),
    ...(range ?? []).map(Math.abs),
  );
  const x = (n: number) => 200 + (n / span) * 170;
  return (
    <article>
      <h3>
        Cache {row.cache === "cold" ? "frio" : "aquecido"} ·{" "}
        {row.primary === "ttft_ns" ? "TTFT" : "TPOT"}
      </h3>
      <p>
        {row.pairs} pares · {row.families} famílias · {row.failures} falhas na
        campanha
      </p>
      {range && row.gain != null ? (
        <>
          <svg
            viewBox="0 0 400 50"
            role="img"
            aria-label="Ganho percentual com intervalo de confiança"
          >
            <line x1={20} y1={25} x2={380} y2={25} stroke="#a1b9ab" />
            <line x1={200} y1={4} x2={200} y2={46} stroke="#28342e" />
            <line
              x1={x(range[0])}
              x2={x(range[1])}
              y1={25}
              y2={25}
              stroke="#14533c"
              strokeWidth={5}
            />
            <circle cx={x(row.gain)} cy={25} r={7} fill="#154635" />
          </svg>
          <p>
            Ganho médio {fmt(row.gain)}% · IC 95% de {fmt(range[0])}% a{" "}
            {fmt(range[1])}%.
          </p>
        </>
      ) : (
        <p>Amostra insuficiente para estimar o intervalo.</p>
      )}
      <small>{row.reason}</small>
    </article>
  );
}
export function Compare({ mode }: { mode: (s: string) => void }) {
  const params = new URLSearchParams(location.hash.split("?")[1]);
  const [list, set] = useState<Status[]>([]);
  const [a, left] = useState(params.get("a") ?? "");
  const [b, right] = useState(params.get("b") ?? "");
  const [campaign, study] = useState(params.get("campaign") ?? "");
  const [effects, chart] = useState<Effects[]>([]);
  const [result, display] = useState<Comparison>();
  const [step, pending] = useState("");
  const [error, fail] = useState("");
  const [kind, choose] = useState("manual");
  const [rule, ruleSet] = useState("none");
  async function load() {
    try {
      set((await api.runs({ state: "succeeded", limit: 100 })).items);
    } catch (e) {
      fail(message(e));
    }
  }
  useEffect(() => {
    void load();
  }, []);
  useEffect(() => {
    let live = true;
    display(undefined);
    if (a && b) {
      fail("");
      api
        .comparison({ left: a, right: b, exploratory: true })
        .then((d) => {
          if (live) {
            display(d);
            mode(
              [
                ...new Set(
                  [d.left, d.right].map(
                    (v) =>
                      sourceLabel[String(v.parameters.source)] ??
                      "Origem ausente",
                  ),
                ),
              ].join(" / "),
            );
          }
        })
        .catch((e) => {
          if (live) fail(message(e));
        });
    }
    return () => {
      live = false;
    };
  }, [a, b, mode]);
  useEffect(() => {
    let live = true;
    chart([]);
    if (campaign)
      api
        .effects(campaign)
        .then((v) => {
          if (live) chart(v);
        })
        .catch((e) => {
          if (live) fail(message(e));
        });
    return () => {
      live = false;
    };
  }, [campaign]);
  async function paired() {
    try {
      fail("");
      left("");
      right("");
      const ids = [];
      for (const arm of ["A", "B"]) {
        pending("Executando " + arm + "…");
        const key = crypto.randomUUID();
        const id = (
          kind === "manual"
            ? await api.submit({ key, policy: arm === "A" ? "lru" : rule })
            : await api.lab({
                key,
                resource: kind === "mini" ? "mini" : "granite-cpu",
                example: kind === "mini" ? undefined : kind,
                policy: arm === "A" ? "lru" : "contextual",
                capacity: 2,
                max_new_tokens: kind === "mini" ? 3 : 16,
              })
        ).run_id;
        ids.push(id);
        while (true) {
          const status = (await api.detail(id)).status;
          if (status === "succeeded") break;
          if (
            ["cancelled", "failed", "blocked", "interrupted"].includes(status)
          ) {
            fail("Par incompleto. Consulte a execução " + id.slice(0, 8) + ".");
            return;
          }
          await new Promise((f) => setTimeout(f, 1500));
        }
      }
      await load();
      left(ids[0]);
      right(ids[1]);
    } catch (e) {
      fail(message(e));
    } finally {
      pending("");
    }
  }
  const options = list
    .filter((v) => v.op !== "prepare" && v.op !== "campaign")
    .map((r) => (
      <option key={r.run_id} value={r.run_id}>
        {r.run_id.slice(0, 8)} · {new Date(r.created).toLocaleString("pt-BR")}
      </option>
    ));
  const campaigns = list.filter((r) => r.op === "campaign");
  return (
    <div className="stack">
      <section className="panel">
        <h2>Comparar execuções</h2>
        <div className="row">
          <label>
            Controle A
            <select
              value={a}
              disabled={!!step}
              onChange={(e) => left(e.target.value)}
            >
              <option value="">Selecione</option>
              {options}
            </select>
          </label>
          <button
            disabled={!a || !b || !!step}
            onClick={() => {
              left(b);
              right(a);
            }}
          >
            <ArrowRightLeft />
            Inverter
          </button>
          <label>
            Tratamento B
            <select
              disabled={!!step}
              value={b}
              onChange={(e) => right(e.target.value)}
            >
              <option value="">Selecione</option>
              {options}
            </select>
          </label>
        </div>
        <div className="row">
          <label>
            Novo par com LRU
            <select
              disabled={!!step}
              value={kind}
              onChange={(e) => choose(e.target.value)}
            >
              <option value="manual">Demonstração offline</option>
              <option value="mini">Miniatura CPU</option>
              <option value="email-pt">Granite · E-mail</option>
              <option value="python-pt">Granite · Python</option>
            </select>
          </label>
          {kind === "manual" ? (
            <label>
              Política B
              <select
                value={rule}
                disabled={!!step}
                onChange={(e) => ruleSet(e.target.value)}
              >
                <option value="none">Sem cache</option>
                <option value="fifo">FIFO</option>
                <option value="lfu">LFU</option>
              </select>
            </label>
          ) : (
            <span>B · Contextual</span>
          )}
          <button className="primary" disabled={!!step} onClick={paired}>
            <Play />
            {step || "Executar par"}
          </button>
        </div>
        {error && <p role="alert">{error}</p>}
      </section>
      {result && (
        <>
          <Costs data={result} />
          {!result.incompatible.length && (
            <a
              href={
                "#relatorios?id=" +
                result.left.run_id +
                "&b=" +
                result.right.run_id
              }
            >
              Exportar comparação
            </a>
          )}
        </>
      )}
      {!!campaigns.length && (
        <section className="panel">
          <h2>Ganho por campanha</h2>
          {campaign && (
            <a href={"#relatorios?id=" + campaign}>Exportar campanha</a>
          )}
          <label>
            Plano executado
            <select value={campaign} onChange={(e) => study(e.target.value)}>
              <option value="">Selecione</option>
              {campaigns.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {r.run_id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
          <p>
            Ganho em relação ao controle, (A − B) / A. À esquerda de zero, A é
            mais rápido. Custos de simulação não representam inferência.
          </p>
          {effects.map((r) => (
            <Gain key={r.cache} row={r} />
          ))}
        </section>
      )}
    </div>
  );
}
