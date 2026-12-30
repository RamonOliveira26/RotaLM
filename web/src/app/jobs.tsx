import { useState, useRef, useEffect } from "react";
import { api, LocalError, type StreamEvent, type Summary } from "../api/client";

export const statusLabel: Record<string, string> = {
  queued: "Na fila",
  preparing: "Preparando",
  running: "Em execução",
  finalizing: "Finalizando",
  cancel_requested: "Cancelamento solicitado",
  cancelled: "Cancelada",
  succeeded: "Concluída",
  failed: "Falhou",
  blocked: "Bloqueada",
  interrupted: "Interrompida",
};
export const sourceLabel: Record<string, string> = {
  synthetic: "Sintético",
  public_trace: "Replay público",
  local_trace: "Replay local",
  live_model: "Modelo real",
};
export const message = (err: unknown) =>
  err instanceof LocalError
    ? [err.message, err.action].join(" ")
    : "Sem conexão com o serviço local. Confira o servidor e tente novamente.";
export const bytes = (n: number) =>
  new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 }).format(
    n / (n >= 2 ** 30 ? 2 ** 30 : 2 ** 20),
  ) + (n >= 2 ** 30 ? " GiB" : " MiB");
export function useJob(initial = "") {
  const [id, setId] = useState(initial);
  const [status, update] = useState("");
  const [error, fail] = useState("");
  const [busy, pending] = useState(false);
  const [result, finish] = useState<Summary>();
  const [text, write] = useState("");
  const [gap, warn] = useState(false);
  const [attempt, refresh] = useState(0);
  const lock = useRef(false);
  const sent = useRef({ key: "", signature: "" });
  const first = useRef({ arrival: 0, production: "" });
  async function submit(
    signature: string,
    request: (key: string) => Promise<{ run_id: string }>,
  ) {
    if (lock.current || busy) return;
    lock.current = true;
    pending(true);
    fail("");
    finish(undefined);
    write("");
    warn(false);
    update("queued");
    setId("");
    if (sent.current.signature !== signature)
      sent.current = { signature, key: crypto.randomUUID() };
    try {
      const answer = await request(sent.current.key);
      sent.current = { key: "", signature: "" };
      setId(answer.run_id);
    } catch (err) {
      fail(message(err));
      pending(false);
      update("");
    } finally {
      lock.current = false;
    }
  }
  useEffect(() => {
    if (!id) return;
    let active = true;
    let events: EventSource | undefined;
    let last = 0;
    let retry: ReturnType<typeof setTimeout> | undefined;
    first.current = { arrival: 0, production: "" };
    write("");
    warn(false);
    fail("");
    pending(true);
    async function sync() {
      try {
        const info = await api.detail(id);
        if (!active) return;
        update(info.status);
        if (
          ["cancelled", "failed", "interrupted", "blocked"].includes(
            info.status,
          )
        ) {
          pending(false);
          return;
        }
        events = api.events(id);
        events.onerror = () => {
          events?.close();
          if (active) {
            fail("Conexão interrompida. Consultando o estado da execução…");
            retry = setTimeout(sync, 1600);
          }
        };
        for (const type of ["progress", "token", "warning", "end", "failure"])
          events.addEventListener(type, async (event) => {
            if (!active) return;
            const msg: StreamEvent = JSON.parse((event as MessageEvent).data);
            if (msg.run_id !== id || msg.seq <= last) return;
            last = msg.seq;
            fail("");
            first.current.arrival ||= performance.now();
            if (msg.data.status) update(String(msg.data.status));
            if (type === "token") {
              first.current.production ||= String(msg.data.produced_ns);
              write((prev) => prev + String(msg.data.text));
            }
            if (type === "warning") warn(true);
            if (type === "failure" || type === "end") {
              events?.close();
              if (msg.data.status === "succeeded") {
                try {
                  const data = await api.summary(id);
                  if (active) finish(data);
                } catch (err) {
                  if (active) fail(message(err));
                }
              }
              if (active) pending(false);
            }
          });
      } catch (err) {
        if (active) {
          fail(message(err));
          pending(false);
        }
      }
    }
    void sync();
    return () => {
      active = false;
      events?.close();
      clearTimeout(retry);
    };
  }, [id, attempt]);
  return {
    id,
    busy,
    status,
    error,
    result,
    text,
    gap,
    first,
    submit,
    fail,
    clear() {
      if (!busy) {
        setId("");
        write("");
        warn(false);
        finish(undefined);
        fail("");
        update("");
        sent.current = { key: "", signature: "" };
      }
    },
    async cancel() {
      try {
        await api.cancel(id);
      } catch (err) {
        fail(message(err));
      }
    },
    reconnect() {
      refresh((x) => x + 1);
    },
  };
}
export type Job = ReturnType<typeof useJob>;
export function Progress({ job }: { job: Job }) {
  const bad = ["failed", "interrupted", "blocked"].includes(job.status);
  return (
    <>
      {(job.status || job.error) && (
        <div className="progress">
          <div role="status">
            {statusLabel[job.status]}{" "}
            {job.id && <code>#{job.id.slice(0, 8)}</code>}
          </div>
          {job.busy && job.id && (
            <button
              onClick={job.cancel}
              disabled={job.status === "cancel_requested"}
            >
              Cancelar
            </button>
          )}
          {bad && (
            <p role="alert">
              O trabalho não foi concluído. Confira o diagnóstico e os arquivos
              antes de repetir.
            </p>
          )}
          {job.error && <p role="alert">{job.error}</p>}
          {job.error && job.id && (
            <button onClick={job.reconnect}>Reconectar</button>
          )}
        </div>
      )}
    </>
  );
}
