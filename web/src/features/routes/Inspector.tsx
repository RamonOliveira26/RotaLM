import { useEffect, useState } from "react";
import { api, type Window, type Summary, type Status } from "../../api/client";
import { sourceLabel, message } from "../../app/jobs";

const labels = {
  experts: "Solicitado",
  hits: "Acerto",
  demand_loads: "Carregado",
  waiting: "Aguardando",
  prediction: "Previsto",
  omitted: "Omitido",
  shared: "Compartilhado",
  evicted: "Expulso",
};
type Field = keyof typeof labels;
type Route = Record<string, unknown> & {
  layer: number;
  phase: string;
  token_pos: number;
  request: number;
  experts: number[];
  transfers?: { event_id: string; expert: number }[];
};
const glyphs = {
  experts: "○",
  hits: "●",
  demand_loads: "↓",
  waiting: "◷",
  prediction: "◇",
  omitted: "×",
  shared: "≋",
  evicted: "↑",
};
const keys = Object.keys(labels) as Field[];
function numbers(value: unknown) {
  return Array.isArray(value)
    ? value.length
      ? value.join(", ")
      : "Nenhum"
    : "Sem captura";
}
function marks(group: Route[]) {
  return keys.filter((k) =>
    group.some((row) => Array.isArray(row[k]) && row[k].length),
  );
}
function Detail({ row, policy }: { row: Route; policy: string }) {
  return (
    <section className="panel" aria-label="Detalhe da rota">
      <h2>
        Posição {row.token_pos} · camada {row.layer}
      </h2>
      <p>
        Pedido {row.request} · {row.phase} · {policy}
      </p>
      <dl className="stats">
        {keys.map((k) => (
          <div key={k}>
            <dt>{labels[k]}</dt>
            <dd>{numbers(row[k])}</dd>
          </div>
        ))}
      </dl>
      <p>
        Pesos originais · {numbers(row.weights)}
        <br />
        Pesos efetivos · {numbers(row.effective_weights)}
      </p>
      <p>
        Transferências ·{" "}
        {row.transfers
          ?.map((t) => t.event_id + " (E" + t.expert + ")")
          .join(", ") ?? "Sem captura"}
        {row.transfers?.length === 0 ? "Nenhuma" : ""}
      </p>
      {Array.isArray(row.omitted) && row.omitted.length > 0 && (
        <strong>Seleção experimental omitiu parte do grupo solicitado.</strong>
      )}
      {Array.isArray(row.waiting) && row.waiting.length > 0 && (
        <strong>A demanda aguardou uma transferência pendente.</strong>
      )}
    </section>
  );
}
function Matrix({
  rows,
  select,
  index,
  zoom,
}: {
  rows: Route[];
  select: (i: number) => void;
  index: number;
  zoom: number;
}) {
  const [scroll, move] = useState(0);
  const layers = [...new Set(rows.map((r) => r.layer))].sort((a, b) => a - b);
  const cols = [
    ...new Set(rows.map((r) => r.token_pos - (r.token_pos % zoom))),
  ].sort((a, b) => a - b);
  const top = Math.min(
    Math.max(Math.floor(scroll / 46) - 2, 0),
    Math.max(0, layers.length - 10),
  );
  const visible = layers.slice(top, top + 10);
  return (
    <div
      className="matrix scroller"
      onScroll={(e) => move(e.currentTarget.scrollTop)}
    >
      <table aria-label="Mapa de posições por camada">
        <thead>
          <tr>
            <th>Camada</th>
            {cols.map((p) => (
              <th key={p}>
                {p}
                {zoom > 1 ? "–" + (p + zoom - 1) : ""}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr aria-hidden>
            <td
              colSpan={cols.length + 1}
              style={{ height: top * 46, padding: 0, border: 0 }}
            />
          </tr>
          {visible.map((l) => (
            <tr key={l}>
              <th scope="row">{l}</th>
              {cols.map((p) => {
                const group = rows.filter(
                  (r) =>
                    r.layer === l && r.token_pos >= p && r.token_pos < p + zoom,
                );
                const symbols = marks(group);
                return (
                  <td key={p}>
                    {group.length ? (
                      <button
                        aria-label={
                          "Camada " +
                          l +
                          ", posição " +
                          p +
                          ", " +
                          group.length +
                          " linhas, " +
                          symbols.map((k) => labels[k]).join(", ")
                        }
                        aria-pressed={group.includes(rows[index])}
                        onClick={() => {
                          const current = group.indexOf(rows[index]);
                          select(
                            rows.indexOf(group[(current + 1) % group.length]),
                          );
                        }}
                      >
                        {symbols.map((k) => (
                          <span key={k} className={"symbol " + k}>
                            {glyphs[k]}
                          </span>
                        ))}
                        {group.length > 1 && " ×" + group.length}
                      </button>
                    ) : (
                      "—"
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
          <tr aria-hidden>
            <td
              colSpan={cols.length + 1}
              style={{
                height: Math.max(0, layers.length - top - visible.length) * 46,
                padding: 0,
                border: 0,
              }}
            />
          </tr>
        </tbody>
      </table>
    </div>
  );
}
export function Inspector({ mode }: { mode: (v: string) => void }) {
  const incoming =
    new URLSearchParams(location.hash.split("?")[1]).get("id") || "";
  const [runs, list] = useState<Status[]>([]);
  const [id, pick] = useState(incoming);
  const [layer, filter] = useState("");
  const [phase, setPhase] = useState<"decode" | "prefill" | null>(null);
  const [event, show] = useState<Field>("experts");
  const [offset, skip] = useState(0);
  const [zoom, scale] = useState(1);
  const [summary, set] = useState<Summary>();
  const [data, draw] = useState<Window>();
  const [index, select] = useState(0);
  const [error, fail] = useState("");
  useEffect(() => {
    let live = true;
    api
      .runs({ state: "succeeded", limit: 100 })
      .then(({ items }) => {
        if (!live) return;
        const candidates = items.filter(
          (r) => !["prepare", "campaign", "generate"].includes(r.op ?? ""),
        );
        list(candidates);
        if (!incoming && candidates.length) pick(candidates[0].run_id);
      })
      .catch((e) => fail(message(e)));
    return () => {
      live = false;
    };
  }, [incoming]);
  useEffect(() => {
    if (!id) return;
    let live = true;
    set(undefined);
    api
      .summary(id)
      .then((s) => {
        if (live) {
          set(s);
          mode(sourceLabel[String(s.parameters.source)] ?? "Origem ausente");
        }
      })
      .catch((e) => {
        if (live) fail(message(e));
      });
    return () => {
      live = false;
    };
  }, [id, mode]);
  useEffect(() => {
    if (!id) return;
    let live = true;
    fail("");
    draw(undefined);
    select(0);
    api
      .window(id, {
        offset,
        layer: layer === "" ? null : Number(layer),
        event,
        phase,
      })
      .then((v) => {
        if (live) draw(v);
      })
      .catch((e) => {
        if (live) fail(message(e));
      });
    return () => {
      live = false;
    };
  }, [id, offset, event, phase, layer]);
  const rows = (data?.items ?? []) as Route[];
  return (
    <div className="stack">
      <section className="panel">
        <div className="row">
          <label>
            Execução
            <select
              value={id}
              onChange={(e) => (location.hash = "rotas?id=" + e.target.value)}
            >
              {id && !runs.find((r) => r.run_id === id) && (
                <option value={id}>{id.slice(0, 8)}</option>
              )}
              {runs.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {r.run_id.slice(0, 8)} ·{" "}
                  {new Date(r.created).toLocaleString("pt-BR")}
                </option>
              ))}
            </select>
          </label>
          <label>
            Camada
            <input
              type="number"
              placeholder="Todas"
              min={0}
              max={4095}
              value={layer}
              onChange={(e) => {
                filter(e.target.value);
                skip(0);
              }}
            />
          </label>
          <label>
            Fase
            <select
              value={phase ?? ""}
              onChange={(e) => {
                setPhase((e.target.value as typeof phase) || null);
                skip(0);
              }}
            >
              <option value="">Todas</option>
              <option value="prefill">Entrada</option>
              <option value="decode">Decodificação</option>
            </select>
          </label>
          <label>
            Evento
            <select
              value={event}
              onChange={(e) => {
                show(e.target.value as Field);
                skip(0);
              }}
            >
              {keys.map((k) => (
                <option value={k} key={k}>
                  {labels[k]}
                </option>
              ))}
            </select>
          </label>
        </div>
        {summary && (
          <p>
            {String(summary.parameters.profile ?? "Traço importado")} ·{" "}
            {summary.routes} rotas no manifesto
          </p>
        )}
        {error && <p role="alert">{error}</p>}
        {!id && !error && (
          <p>
            Nenhum registro selecionado.{" "}
            <a href="#inicio">Testar demonstração</a>
          </p>
        )}
        {id && !data && !error && <p role="status">Consultando rotas…</p>}
        {data && (
          <dl className="stats">
            {[
              ["Linhas filtradas", data.total],
              ["Demandas", data.demands],
              ["Acertos", data.hits],
              ["Transferências únicas", data.transfers],
            ].map(([label, v]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{v ?? "Sem captura"}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>
      {data && !data.total && (
        <p>
          {data.captured
            ? "Nenhuma ocorrência do evento."
            : "Sem captura para este filtro."}
        </p>
      )}
      {data && !!rows.length && (
        <>
          <section className="panel">
            <div className="row">
              <h2>Mapa de rotas</h2>
              <label>
                Posições por coluna
                <select
                  value={zoom}
                  onChange={(e) => scale(Number(e.target.value))}
                >
                  {[1, 4, 16, 64].map((i) => (
                    <option key={i}>{i}</option>
                  ))}
                </select>
              </label>
            </div>
            <div className="legend">
              {keys.map((k) => (
                <span key={k}>
                  <b className={"symbol " + k}>{glyphs[k]}</b> {labels[k]}
                </span>
              ))}
            </div>
            <Matrix
              key={offset + "-" + zoom}
              rows={rows}
              select={select}
              index={index}
              zoom={zoom}
            />
            <small>
              Janela da página atual. Clique novamente para alternar os
              registros de uma célula agrupada. Travessão indica ausência de
              linha nesta janela.
            </small>
            <div className="row">
              <button
                disabled={!offset}
                onClick={() => skip(Math.max(0, offset - 96))}
              >
                Anterior
              </button>
              <span>
                {offset + 1}–{offset + rows.length} de {data.total}
              </span>
              <button disabled={!data.next} onClick={() => skip(data.next!)}>
                Próxima
              </button>
            </div>
          </section>
          {rows[index] && (
            <Detail
              row={rows[index]}
              policy={String(summary?.parameters.policy ?? "Registro local")}
            />
          )}
          <section className="panel">
            <h2>Tabela de rotas</h2>
            <div className="scroller">
              <table>
                <thead>
                  <tr>
                    {[
                      "Pedido",
                      "Posição",
                      "Camada",
                      "Fase",
                      "Especialistas",
                      "Acertos",
                      "Eventos",
                    ].map((v) => (
                      <th key={v}>{v}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => (
                    <tr key={i}>
                      <td>{r.request}</td>
                      <td>
                        <button
                          aria-pressed={index === i}
                          onClick={() => select(i)}
                        >
                          {r.token_pos}
                        </button>
                      </td>
                      <td>{r.layer}</td>
                      <td>{r.phase}</td>
                      <td>{numbers(r.experts)}</td>
                      <td>
                        {Array.isArray(r.hits) ? r.hits.length : "Sem captura"}
                      </td>
                      <td>
                        {marks([r])
                          .map((k) => labels[k])
                          .join(", ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
