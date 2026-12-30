import { useEffect, useState } from "react";
import { api, type ReportRequest, type Grade } from "../../api/client";
import { message } from "../../app/jobs";
import { Download } from "lucide-react";

type Form = Record<string, string>;
const fields = [
  ["correct", "Correção", 50],
  ["follows", "Restrições", 30],
  ["clarity", "Clareza", 20],
] as const;
function Review() {
  const [key, id] = useState("");
  const [forms, set] = useState<Form[]>([]);
  const [person, who] = useState("");
  const [error, fail] = useState("");
  const [saved, done] = useState(false);
  async function open() {
    fail("");
    done(false);
    set([]);
    try {
      set(await api.blind_forms(key));
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <section className="panel">
      <h2>Revisão cega</h2>
      <p>
        Use o identificador fornecido pelo responsável pelo estudo. Cada
        avaliador pode registrar uma rubrica por resposta.
      </p>
      <label>
        ID de revisão
        <input
          maxLength={32}
          autoComplete="off"
          value={key}
          onChange={(e) => {
            id(e.target.value);
            set([]);
            done(false);
          }}
        />
      </label>
      <button disabled={!/^[a-f0-9]{32}$/.test(key)} onClick={open}>
        Abrir rubrica
      </button>
      {forms.length > 0 && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const values = new FormData(e.currentTarget);
            const grades: Record<string, Grade> = {};
            for (const f of forms) {
              const g = { correct: 0, follows: 0, clarity: 0 };
              for (const [k] of fields) g[k] = Number(values.get(f.id + k));
              grades[f.id] = g;
            }
            try {
              await api.submit_grades(key, { reviewer: person, grades });
              set([]);
              done(true);
              fail("");
            } catch (e) {
              fail(message(e));
            }
          }}
        >
          <p>{forms[0].prompt}</p>
          <p>{forms[0].rubric}</p>
          <label>
            Código do avaliador
            <input
              required
              value={person}
              onChange={(e) => who(e.target.value)}
              autoComplete="off"
            />
          </label>
          {forms.map((f) => (
            <fieldset key={f.id}>
              <legend>{f.id}</legend>
              <pre>{f.answer}</pre>
              <div className="history-filters">
                {fields.map(([k, s, max]) => (
                  <label key={k}>
                    {s} até {max}
                    <input
                      type="number"
                      min={0}
                      max={max}
                      required
                      name={f.id + k}
                    />
                  </label>
                ))}
              </div>
            </fieldset>
          ))}
          <button
            className="primary"
            disabled={!/^[a-zA-Z0-9_-]{2,32}$/.test(person)}
          >
            Salvar avaliações
          </button>
        </form>
      )}
      {saved && <p role="status">Rubricas salvas.</p>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
export function Reports({ mode }: { mode: (s: string) => void }) {
  const params = new URLSearchParams(location.hash.split("?")[1]);
  const run = params.get("id") || "";
  const against = params.get("b") || null;
  const [format, choose] = useState<ReportRequest["format"]>("zip");
  const [details, toggle] = useState(false);
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const [info, show] = useState("");
  const [real, model] = useState<boolean>();
  useEffect(() => {
    mode("Local");
    if (run)
      void api
        .summary(run)
        .then((r) => model(r.parameters.source === "live_model"))
        .catch((e) => fail(message(e)));
  }, [mode, run]);
  async function download() {
    wait(true);
    fail("");
    try {
      const { data } = await api.report_download({
        run,
        against,
        format,
        details,
      });
      const blob = new Blob(
        [Uint8Array.from(atob(data), (c) => c.charCodeAt(0))],
        { type: "application/octet-stream" },
      );
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "rotalm-" + run + (against ? "-par" : "") + "." + format;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    } catch (e) {
      fail(
        "Confira a compatibilidade e a permissão para detalhes. " + message(e),
      );
    } finally {
      wait(false);
    }
  }
  async function verify(file: File) {
    show("");
    fail("");
    if (file.size > 16 * 1024 * 1024) {
      fail("O limite é 16 MiB.");
      return;
    }
    wait(true);
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      let raw = "";
      for (let i = 0; i < bytes.length; i += 8192)
        raw += String.fromCharCode(...bytes.subarray(i, i + 8192));
      const v = await api.verify_upload({ data: btoa(raw) });
      show(
        "Integridade confirmada · " +
          v.files +
          " arquivos · " +
          v.rows +
          " observações · " +
          (v.compatible ? "versão compatível" : "versão diferente") +
          (v.requires_model ? " · requer pesos para regenerar" : ""),
      );
    } catch {
      fail(
        "Verificação falhou. Confira a integridade, os nomes e a versão do pacote.",
      );
    } finally {
      wait(false);
    }
  }
  return (
    <div className="reports">
      <section className="panel">
        <h2>Exportação local</h2>
        {run ? (
          <>
            <code>
              {run} {against && " / " + against}
            </code>
            <p>
              O arquivo fica nesta máquina até você compartilhá-lo. Inclui
              identificadores, origem, ambiente, políticas, custos, falhas e
              incerteza. Textos e pesos ficam de fora.
            </p>
            {real !== undefined && (
              <p>
                {real
                  ? "Regerar exige os pesos do modelo."
                  : "Confira os dados e o protocolo de origem para repetir."}
              </p>
            )}
            <label>
              Formato
              <select
                value={format}
                onChange={(e) =>
                  choose(e.target.value as ReportRequest["format"])
                }
              >
                {["zip", "pdf", "html", "json", "md"].map((k) => (
                  <option key={k} value={k}>
                    {k.toUpperCase()}
                  </option>
                ))}
              </select>
            </label>
            {format === "zip" && (
              <p>
                Inclui também requisitos, observações, contagens e somas de
                verificação.
              </p>
            )}
            <label>
              <input
                type="checkbox"
                checked={details}
                onChange={(e) => toggle(e.target.checked)}
              />{" "}
              Incluir nomes de exemplos públicos
            </label>
            <button
              className="primary"
              disabled={busy || real === undefined}
              onClick={download}
            >
              <Download />
              Baixar {format.toUpperCase()}
            </button>
          </>
        ) : (
          <a href="#historico">Escolher execução no histórico</a>
        )}
      </section>
      <section className="panel">
        <h2>Verificar pacote</h2>
        <label>
          Pacote ZIP
          <input
            type="file"
            accept=".zip"
            disabled={busy}
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) void verify(f);
            }}
          />
        </label>
        {info && <p role="status">{info}</p>}
      </section>
      {error && <p role="alert">{error}</p>}
      <Review />
    </div>
  );
}
