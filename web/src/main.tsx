import { Reports } from "./features/reports/Reports";
import { HistoryView } from "./features/history/HistoryView";
import { Studies } from "./features/studies/Studies";
import { Compare } from "./features/compare/Compare";
import { Inspector } from "./features/routes/Inspector";
import { Lab } from "./features/lab/Lab";
import { Setup } from "./features/setup/Setup";
import { Component, useEffect, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  History,
  FileText,
  House,
  FlaskConical,
  Network,
  Layers3,
  Columns2,
  Database,
  ArrowRight,
  LockKeyhole,
  RotateCw,
  Monitor,
  ChevronRight,
} from "lucide-react";
import { api, LocalError, type Capabilities } from "./api/client";
import "@fontsource-variable/manrope/index.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./app/style.css";

const links = [
  ["inicio", "Início", House],
  ["laboratorio", "Laboratório", FlaskConical],
  ["rotas", "Rotas", Network],
  ["experimentos", "Experimentos", Layers3],
  ["comparacoes", "Comparações", Columns2],
  ["recursos", "Recursos", Database],
  ["historico", "Histórico", History],
  ["relatorios", "Relatórios", FileText],
] as const;
function Logo() {
  return (
    <div className="logo">
      <svg aria-hidden width="34" height="34" viewBox="0 0 34 34" fill="none">
        <rect width="34" height="34" rx="9" fill="#105840" />
        <path
          d="M8 10H15C22 10 17 24 25 24M8 24H12C19 24 16 10 25 10"
          stroke="#dafe92"
          strokeWidth="2.4"
        />
        {[
          [8, 10],
          [8, 24],
          [25, 10],
          [25, 24],
        ].map(([x, y]) => (
          <circle key={x + y} cx={x} cy={y} r="2.7" fill="#f8fff1" />
        ))}
      </svg>
      RotaLM
    </div>
  );
}

function Diagram() {
  const active = [
    [1, 4],
    [2, 4],
    [1, 3],
    [0, 3],
    [1, 4],
  ];
  return (
    <svg
      className="diagram"
      viewBox="0 0 490 286"
      role="img"
      aria-label="Ilustração de duas rotas entre cinco camadas de especialistas"
    >
      <defs>
        <pattern id="dots" width="16" height="16" patternUnits="userSpaceOnUse">
          <circle cx="4" cy="4" r="1" fill="#b3dcc2" opacity=".18" />
        </pattern>
      </defs>
      <rect width="490" height="286" fill="url(#dots)" />
      {active.map((row, i) =>
        row.map((n, j) => {
          const y = 36 + 50 * n;
          const next = i === 4 ? 136 : 36 + 50 * active[i + 1][j];
          const x = 65 + i * 90;
          return (
            <g key={j + "-" + i}>
              <path
                d={`M${x} ${y} C${x + 42} ${y} ${x + 48} ${next} ${x + 90} ${next}`}
                fill="none"
                stroke={j ? "#72dcb5" : "#dafd94"}
                strokeWidth="2.5"
              />
              {i === 0 && (
                <path
                  d={`M-10 136 Q20 136 28 ${y} H65`}
                  stroke={j ? "#72dcb5" : "#dafd94"}
                  fill="none"
                  strokeWidth="2.5"
                />
              )}
            </g>
          );
        }),
      )}
      {active.map((row, i) =>
        Array.from({ length: 5 }, (_, n) => {
          const index = row.indexOf(n);
          const x = 65 + i * 90,
            y = 36 + 50 * n;
          return (
            <g key={i + ":" + n}>
              <rect
                x={x - 16}
                y={y - 13}
                width="32"
                height="26"
                rx="6"
                stroke={index < 0 ? "#46746c" : "#b5efae"}
                fill={index < 0 ? "#17463d" : index ? "#72dcb5" : "#dafd94"}
              />
              <text
                x={x}
                y={y + 4}
                textAnchor="middle"
                fill={index < 0 ? "#9dbcb2" : "#133c31"}
                fontSize="11"
                fontFamily="IBM Plex Mono"
              >
                0{n}
              </text>
            </g>
          );
        }),
      )}
    </svg>
  );
}
function Pairing({
  onReady,
  expired,
}: {
  onReady: () => void;
  expired: boolean;
}) {
  const [code, set] = useState("");
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  return (
    <main className="pairing">
      <div className="cover">
        <Logo />
        <Diagram />
        <div>
          <span className="eyebrow">Laboratório de inferência local</span>
          <h2>
            Acompanhe o caminho
            <br />
            de cada token.
          </h2>
        </div>
      </div>
      <section>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            wait(true);
            try {
              await api.pair({ code: code.trim() });
              onReady();
            } catch (e) {
              fail(
                e instanceof LocalError
                  ? "Código inválido ou expirado. Confira o terminal ou reinicie o servidor."
                  : "O serviço local está indisponível.",
              );
            } finally {
              set("");
              wait(false);
            }
          }}
        >
          <div className="seal">
            <LockKeyhole />
          </div>
          <h1>{expired ? "Sessão expirada" : "Conectar ao RotaLM"}</h1>
          <p>
            {expired
              ? "Reinicie o serviço local e use o novo código."
              : "Digite o código de uso único exibido no terminal desta máquina."}
          </p>
          <label>
            Código de pareamento
            <input
              autoFocus
              autoComplete="off"
              spellCheck={false}
              required
              type="password"
              value={code}
              onChange={(e) => set(e.target.value)}
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={!code.trim() || busy}>
            Conectar <ArrowRight />
          </button>
          <small>O código é válido por 5 minutos.</small>
        </form>
      </section>
    </main>
  );
}
class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <Notice title="Não foi possível exibir esta página." />
    ) : (
      this.props.children
    );
  }
}
function Notice({ title, action }: { title: string; action?: () => void }) {
  return (
    <section className="notice">
      <h2>{title}</h2>
      {action ? (
        <button onClick={action}>
          <RotateCw />
          Tentar novamente
        </button>
      ) : (
        <a href="#inicio">Voltar ao início</a>
      )}
    </section>
  );
}
function Screen({ caps }: { caps: Capabilities }) {
  const [mode, changeMode] = useState("Sintético");
  const [url, navigate] = useState(location.hash);
  useEffect(() => {
    function move() {
      changeMode("Sintético");
      navigate(location.hash);
      window.scrollTo(0, 0);
    }
    window.addEventListener("hashchange", move);
    return () => window.removeEventListener("hashchange", move);
  }, []);
  const key = url.slice(1).split("?")[0] || "inicio";
  const current = links.find(([slug]) => slug === key);
  const title =
    key === "inicio"
      ? "Visão geral"
      : (current?.[1] ?? "Página não encontrada");
  useEffect(() => {
    document.title = title + " · RotaLM";
  }, [title]);

  return (
    <div className="shell">
      <a
        className="skip"
        href="#conteudo"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("conteudo")?.focus();
        }}
      >
        Pular para o conteúdo
      </a>
      <aside>
        <Logo />
        <nav aria-label="Principal">
          {links.map(([slug, label, Icon]) => (
            <a
              key={slug}
              aria-current={key === slug ? "page" : undefined}
              href={"#" + slug}
            >
              <Icon />
              {label}
            </a>
          ))}
        </nav>
        <footer>
          <Monitor />
          <div>
            Serviço local<small>API v1 · conectado</small>
          </div>
        </footer>
      </aside>
      <div className="workspace">
        <header>
          <span>Espaço de trabalho</span>
          <ChevronRight />
          <strong>{current?.[1] ?? "Endereço inválido"}</strong>
          <span className="mode">{mode}</span>
        </header>
        <main tabIndex={-1} id="conteudo">
          <div className="title">
            <h1>{title}</h1>
          </div>
          <Boundary key={url}>
            {!current ? (
              <Notice title="Confira o endereço ou volte ao início." />
            ) : key === "rotas" ? (
              <Inspector mode={changeMode} />
            ) : key === "comparacoes" ? (
              <Compare mode={changeMode} />
            ) : key === "experimentos" ? (
              <Studies mode={changeMode} />
            ) : key === "relatorios" ? (
              <Reports mode={changeMode} />
            ) : key === "historico" ? (
              <HistoryView mode={changeMode} />
            ) : key === "laboratorio" ? (
              <Lab caps={caps} mode={changeMode} />
            ) : key === "inicio" || key === "recursos" ? (
              <Setup
                home={key === "inicio"}
                caps={caps}
                mode={changeMode}
                diagram={<Diagram />}
              />
            ) : (
              <section className="panel">
                <h2>Nenhuma execução selecionada</h2>
                <p>
                  Confira os recursos disponíveis antes de escolher um modelo ou
                  uma simulação.
                </p>
                <a href="#recursos">Ver recursos</a>
              </section>
            )}
          </Boundary>
          {!caps.capabilities.cpu_candidate && (
            <div className="hint">
              <Monitor />
              <span>
                Granite em CPU indisponível no diagnóstico atual. A demonstração
                funciona sem pesos.
              </span>
              <a href="#recursos">Ver diagnóstico</a>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
function App() {
  const [caps, ready] = useState<Capabilities>();
  const [phase, set] = useState("loading");
  async function refresh() {
    set("loading");
    try {
      verify(await api.health());
      ready(await api.capabilities());
      set("ready");
    } catch (err) {
      set(
        err instanceof LocalError && err.status === 401
          ? "pair"
          : err instanceof LocalError && err.status === 409
            ? "version"
            : "offline",
      );
    }
  }
  function verify(h: Record<string, number>) {
    if (h.schema_version !== 1)
      throw new LocalError(409, "Versão incompatível");
  }
  useEffect(() => {
    void refresh();
    const expire = () => {
      ready(undefined);
      set("expired");
    };
    window.addEventListener("rotalm-expired", expire);
    return () => window.removeEventListener("rotalm-expired", expire);
  }, []);
  if (phase === "loading")
    return (
      <p className="notice" role="status">
        Conectando ao serviço local…
      </p>
    );
  if (phase === "offline" || phase === "version")
    return (
      <Notice
        title={
          phase === "version"
            ? "Versão incompatível. Atualize o cliente local."
            : "Serviço local indisponível."
        }
        action={refresh}
      />
    );
  return caps ? (
    <Screen caps={caps} />
  ) : (
    <Pairing onReady={refresh} expired={phase === "expired"} />
  );
}
createRoot(document.getElementById("root")!).render(<App />);
