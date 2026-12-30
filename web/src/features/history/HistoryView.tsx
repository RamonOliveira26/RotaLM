import { useState, useEffect } from "react";
import { api } from "../../api/client";
import { message, statusLabel, sourceLabel } from "../../app/jobs";

type Entry = {
  id: string;
  created: string;
  state: string;
  source: string;
  policy: string;
  model: string;
  size: number;
  config: Record<string, unknown>;
  block: string;
  files: { id: string; size: number; purged: null | number }[];
};
type Preview = {
  id: string;
  bytes: number;
  dependencies: string[];
  allowed: ("trash" | "restore" | "purge")[];
};
const labels = {
  source: "Origem",
  policy: "Política",
  model: "Modelo",
  state: "Estado",
};
const actions = {
  trash: "Mover para lixeira",
  restore: "Restaurar",
  purge: "Excluir definitivamente",
};
const name = (s: string) => statusLabel[s] || sourceLabel[s] || s;

function FileMenu({
  run,
  item,
  refresh,
}: {
  run: string;
  item: Entry["files"][number];
  refresh: () => void;
}) {
  const [plan, show] = useState<Preview>();
  const [value, write] = useState("");
  const [error, fail] = useState("");
  async function dispose(action: "preview" | "trash" | "restore" | "purge") {
    fail("");
    try {
      const data = await api.dispose({
        run,
        key: item.id,
        action,
        confirm: value,
      });
      if (action === "preview") show(data as Preview);
      else {
        show(undefined);
        write("");
        refresh();
      }
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <div>
      <code>{item.id}</code> · {item.size} B ·{" "}
      {item.purged === 0 ? "Na lixeira" : "Local"}
      <button className="secondary" onClick={() => void dispose("preview")}>
        Revisar arquivo
      </button>
      {plan && (
        <fieldset>
          <legend>Impacto em {plan.bytes} bytes</legend>
          <p>
            Dependências e tentativas vinculadas ·{" "}
            {plan.dependencies.join(", ") || "Nenhuma"}
          </p>
          {plan.allowed.length === 0 ? (
            <p>Recurso em uso</p>
          ) : (
            <>
              <label>
                Confirmação exata
                <input
                  autoComplete="off"
                  value={value}
                  onChange={(e) => write(e.target.value)}
                />
              </label>
              {plan.allowed.map((a) => (
                <div key={a}>
                  <code>
                    {a} {item.id}
                  </code>
                  <button
                    disabled={value !== a + " " + item.id}
                    onClick={() => void dispose(a)}
                  >
                    {actions[a]}
                  </button>
                </div>
              ))}
            </>
          )}
          <button onClick={() => show(undefined)}>Fechar prévia</button>
        </fieldset>
      )}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}

export function HistoryView({ mode }: { mode: (s: string) => void }) {
  const [items, set] = useState<Entry[]>([]);
  const [filters, filter] = useState<Record<string, string>>({});
  const [date, change] = useState("");
  const [ref, pin] = useState<Entry>();
  const [error, fail] = useState("");
  function refresh() {
    fail("");
    void api
      .history_items()
      .then((r) => set(r as Entry[]))
      .catch((e) => fail(message(e)));
  }
  useEffect(() => {
    mode("Local");
    refresh();
  }, [mode]);
  const keys = Object.keys(labels) as (keyof typeof labels)[];
  const visible = items.filter(
    (r) =>
      r.created.startsWith(date) &&
      keys.every((k) => !filters[k] || filters[k] === r[k]),
  );
  return (
    <section className="panel inventory">
      <h2>Execuções locais</h2>
      <div className="history-filters">
        <label>
          Data UTC
          <input
            type="date"
            value={date}
            onChange={(e) => change(e.target.value)}
          />
        </label>
        {keys.map((k) => (
          <label key={k}>
            {labels[k]}
            <select
              value={filters[k] || ""}
              onChange={(e) => filter({ ...filters, [k]: e.target.value })}
            >
              <option value="">Todos</option>
              {Array.from(new Set(items.map((r) => r[k]))).map((v) => (
                <option key={v} value={v}>
                  {name(v)}
                </option>
              ))}
            </select>
          </label>
        ))}
        <button onClick={refresh}>Atualizar</button>
      </div>
      {error && <p role="alert">{error}</p>}
      <p role="status">
        {visible.length} registros · {visible.reduce((a, r) => a + r.size, 0)}{" "}
        bytes em artefatos, incluindo a lixeira
      </p>
      {visible.map((r) => (
        <details key={r.id}>
          <summary>
            {name(r.source)} ·{" "}
            {r.config.sha256 ? "Campanha" : r.model + " · " + r.policy} ·{" "}
            {name(r.state)} · {r.created.slice(0, 16)}
          </summary>
          <code>{r.id}</code>
          <p>{r.block || "Reprodução depende dos recursos locais."}</p>
          {Object.entries(r.config).map(([k, v]) => (
            <div key={k}>
              {k} · {String(v)}{" "}
              {ref && ref.config[k] !== v && (
                <strong> (referência {String(ref.config[k] ?? "—")})</strong>
              )}
            </div>
          ))}
          <p>
            {r.state === "succeeded" && !r.block.includes("indisponível") && (
              <a href={"#relatorios?id=" + r.id}>Exportar execução</a>
            )}
            <button onClick={() => pin(r)}>Usar como referência</button>
            {ref && ref.id !== r.id && (
              <a href={"#comparacoes?a=" + ref.id + "&b=" + r.id}>
                Comparar resultados
              </a>
            )}
            {r.state === "succeeded" &&
              r.block !== "Resultado indisponível" && (
                <a
                  href={
                    r.config.sha256
                      ? "#experimentos?id=" + r.id
                      : ["mini", "granite-cpu"].includes(r.model)
                        ? "#laboratorio?id=" + r.id
                        : "#rotas?id=" + r.id
                  }
                >
                  Reabrir execução
                </a>
              )}
          </p>
          {r.files.map((item) => (
            <FileMenu key={item.id} run={r.id} item={item} refresh={refresh} />
          ))}
        </details>
      ))}
    </section>
  );
}
