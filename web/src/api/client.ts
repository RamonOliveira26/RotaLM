// RotaLM v1 • gere com python scripts/client.py
export type StreamEvent = { "data": Record<string, unknown>, "run_id": string, "schema_version"?: 1, "sent_ns"?: string | null, "seq": number, "type": "progress" | "token" | "metric" | "warning" | "end" | "failure" }
export type Ballot = { "grades": Record<string, Grade>, "reviewer": string }
export type BundleUpload = { "data": string }
export type Capabilities = { "capabilities": Record<string, unknown>, "examples": Array<string>, "models": Array<string>, "policies": Array<string>, "revision": string, "schema_version": number }
export type Comparison = { "causal": boolean, "differences": Record<string, Record<string, number | null>>, "incompatible": Array<string>, "left": Summary, "right": Summary }
export type Confirmation = { "key": string, "sha256": string, "study": Study }
export type Created = { "location": string, "run_id": string }
export type Disposal = { "action": "preview" | "trash" | "restore" | "purge", "confirm": string, "key": string, "run": string }
export type Effects = { "cache": string, "failures": number, "families": number, "gain": number | null, "interval": Array<number> | null, "pairs": number, "primary": string, "reason": string, "source": string }
export type Export = { "parameters"?: boolean, "run_id": string }
export type Grade = { "clarity": number, "correct": number, "follows": number }
export type Key = { "key": string }
export type LabRequest = { "capacity"?: number | null, "consent"?: boolean, "example"?: string | null, "key": string, "max_new_tokens"?: number, "policy"?: "native" | "lru" | "contextual", "resource"?: "mini" | "granite-cpu", "tau"?: number, "text"?: string | null, "trace"?: boolean }
export type Pair = { "exploratory"?: boolean, "left": string, "right": string }
export type Pairing = { "code": string }
export type Policy = { "capacity": number, "policy": "lru" | "fifo" | "lfu" | "none" | "random", "schema_version": 1 }
export type Preparation = { "key": string, "resource": string }
export type Problem = { "action": string, "code": string, "id": string, "message": string, "severity": string }
export type Progress = { "ahead": number, "completed": number, "failures": number, "pairs": number, "run_id": string, "sha256": string, "status": string, "study": Study }
export type ReportRequest = { "against"?: string | null, "details"?: boolean, "format": "html" | "md" | "json" | "pdf" | "zip", "run": string }
export type Resource = { "compatible": Array<string>, "config"?: Policy | null, "id": string, "kind": "models" | "datasets" | "policies" | "indices", "revision"?: string, "size"?: number | null, "state"?: "installed" | "missing" | "builtin" | "registered" }
export type RunPage = { "items": Array<Status>, "next": number | null }
export type Session = { "expires_s": number, "schema_version": number }
export type Settings = { "budget_bytes"?: number | null, "capacity"?: number | null, "context"?: number, "device"?: "cpu" | "cuda", "execution"?: "full" | "mass" | "conditional", "experimental"?: boolean, "expert_bytes"?: number | null, "experts"?: number, "k_min"?: number, "layers"?: number, "max_new_tokens"?: number, "mode"?: "simulation" | "instrumented" | "timed", "paired_with"?: "lru" | "native" | null, "policy"?: "native" | "lru" | "lfu" | "fifo" | "random" | "none" | "contextual", "precision"?: "fp32" | "bf16", "repetitions"?: number, "sampling"?: "greedy" | "sample", "schema_version"?: number, "seed"?: number, "source"?: "synthetic" | "public_trace" | "local_trace" | "live_model", "tau"?: number, "temperature"?: number, "top_k"?: number }
export type Status = { "created": string, "op": string | null, "previous": string | null, "result": string | null, "run_id": string, "status": string }
export type Study = { "cache"?: Array<"cold" | "warm">, "cases"?: Array<string>, "detailed"?: boolean, "disk_limit_bytes"?: number, "duration_limit_s"?: number, "families"?: Array<string>, "gain_pct"?: number, "index_id"?: string, "max_exclusions"?: number, "memory_limit_bytes"?: number, "prior_bytes"?: number | null, "prior_time_ms"?: number | null, "profile_id"?: string, "quality_margin"?: number, "reserved"?: Array<string>, "runs_limit"?: number, "settings": Settings, "stage"?: "pilot" | "validation" | "confirmation", "threads"?: number, "timeout_s"?: number, "training"?: Array<string>, "validation"?: Array<string> }
export type Submission = { "capacity"?: number | null, "example"?: string | null, "key": string, "max_new_tokens"?: number, "policy"?: string, "resource"?: "manual" | "sage-e1" | "mini" | "granite-cpu", "text"?: string | null, "trace"?: boolean }
export type Summary = { "metrics": Record<string, number | number | null>, "missing": Record<string, string>, "parameters": Record<string, unknown>, "routes": number, "run_id": string, "schema_version"?: 1, "status"?: "succeeded" }
export type TextRequest = { "output": number, "text": string }
export type Upload = { "experts": number, "layers": number, "rows": Array<Record<string, unknown>> }
export type Window = { "captured": number, "demands": number, "hits": number | null, "items": Array<Record<string, unknown>>, "next": number | null, "total": number, "transfers": number | null }
export type rotalm__core__analysis__Page = { "demands": number, "hits": number | null, "items": Array<Record<string, unknown>>, "next": number | null, "total": number }
export type rotalm__core__resources__Page = { "items": Array<Resource>, "next": string | null }

export class LocalError extends Error {
  status: number
  action: string
  constructor(status: number, message: string, action = "") {
    super(message)
    this.status = status
    this.action = action
  }
}

export function verifyVersion(value: number) {
  if (value !== 1) throw new LocalError(409, "Versão incompatível. Atualize o cliente local.")
}

async function request<T>(method: string, path: string, body?: unknown, query?: Record<string, unknown>): Promise<T> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) if (value != null) params.set(key, String(value))
  const response = await fetch(path + (params.size ? "?" + params : ""), {
    method, credentials: "same-origin", headers: { "X-RotaLM": "1", "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body)
  })
  if (response.status === 401 && typeof window !== "undefined") window.dispatchEvent(new Event("rotalm-expired"))
  const data = await response.json()
  if (!response.ok) throw new LocalError(response.status, data.message ?? "Serviço indisponível.", data.action)
  if (data.schema_version !== undefined) verifyVersion(data.schema_version)
  return data as T
}

export const api = {
  artifact(key: string) { return request<unknown>("GET", `/api/v1/artifacts/${encodeURIComponent(key)}`, undefined) },
  launch(body: Confirmation) { return request<Created>("POST", `/api/v1/campaigns`, body) },
  plan(body: Study) { return request<Record<string, unknown>>("POST", `/api/v1/campaigns/plan`, body) },
  effects(run: string) { return request<Array<Effects>>("GET", `/api/v1/campaigns/${encodeURIComponent(run)}/effects`, undefined) },
  campaign_progress(run: string) { return request<Progress>("GET", `/api/v1/campaigns/${encodeURIComponent(run)}/progress`, undefined) },
  capabilities() { return request<Capabilities>("GET", `/api/v1/capabilities`, undefined) },
  comparison(body: Pair) { return request<Comparison>("POST", `/api/v1/comparisons`, body) },
  list_datasets(query: { after?: string, limit?: number } = {}) { return request<rotalm__core__resources__Page>("GET", `/api/v1/datasets`, undefined, query) },
  dispose(body: Disposal) { return request<Record<string, unknown>>("POST", `/api/v1/discard`, body) },
  examples() { return request<Record<string, string>>("GET", `/api/v1/examples`, undefined) },
  prepare_export(body: Export) { return request<Record<string, string>>("POST", `/api/v1/exports`, body) },
  health() { return request<Record<string, number>>("GET", `/api/v1/health`, undefined) },
  import_rows(body: Upload) { return request<Record<string, string>>("POST", `/api/v1/imports`, body) },
  list_indices(query: { after?: string, limit?: number } = {}) { return request<rotalm__core__resources__Page>("GET", `/api/v1/indices`, undefined, query) },
  history_items() { return request<Array<Record<string, unknown>>>("GET", `/api/v1/inventory`, undefined) },
  lab(body: LabRequest) { return request<Created>("POST", `/api/v1/lab`, body) },
  list_models(query: { after?: string, limit?: number } = {}) { return request<rotalm__core__resources__Page>("GET", `/api/v1/models`, undefined, query) },
  list_policies(query: { after?: string, limit?: number } = {}) { return request<rotalm__core__resources__Page>("GET", `/api/v1/policies`, undefined, query) },
  register(body: Policy) { return request<Resource>("POST", `/api/v1/policies`, body) },
  remove(id: string) { return request<Record<string, string>>("DELETE", `/api/v1/policies/${encodeURIComponent(id)}`, undefined) },
  prepare(body: Preparation) { return request<Record<string, string>>("POST", `/api/v1/prepare`, body) },
  report_download(body: ReportRequest) { return request<Record<string, string>>("POST", `/api/v1/reports/download`, body) },
  verify_upload(body: BundleUpload) { return request<Record<string, unknown>>("POST", `/api/v1/reports/verify`, body) },
  resource(kind: string, id: string) { return request<Resource>("GET", `/api/v1/resources/${encodeURIComponent(kind)}/${encodeURIComponent(id)}`, undefined) },
  blind_forms(key: string) { return request<Array<Record<string, string>>>("GET", `/api/v1/reviews/${encodeURIComponent(key)}`, undefined) },
  submit_grades(key: string, body: Ballot) { return request<Record<string, boolean>>("POST", `/api/v1/reviews/${encodeURIComponent(key)}`, body) },
  runs(query: { state?: string | null, operation?: string | null, before?: number | null, limit?: number } = {}) { return request<RunPage>("GET", `/api/v1/runs`, undefined, query) },
  submit(body: Submission) { return request<Created>("POST", `/api/v1/runs`, body) },
  detail(run: string) { return request<Status>("GET", `/api/v1/runs/${encodeURIComponent(run)}`, undefined) },
  cancel(run: string) { return request<Status>("POST", `/api/v1/runs/${encodeURIComponent(run)}/cancel`, undefined) },
  events(run: string) { return new EventSource(`/api/v1/runs/${encodeURIComponent(run)}/events`) },
  retry(run: string, body: Key) { return request<Created>("POST", `/api/v1/runs/${encodeURIComponent(run)}/retry`, body) },
  route_page(run: string, query: { layer?: number | null, start?: number, stop?: number, phase?: "decode" | "prefill" | null, offset?: number, limit?: number } = {}) { return request<rotalm__core__analysis__Page>("GET", `/api/v1/runs/${encodeURIComponent(run)}/routes`, undefined, query) },
  summary(run: string) { return request<Summary>("GET", `/api/v1/runs/${encodeURIComponent(run)}/summary`, undefined) },
  window(run: string, query: { layer?: number | null, phase?: "decode" | "prefill" | null, event?: "experts" | "hits" | "demand_loads" | "waiting" | "prediction" | "omitted" | "shared" | "evicted", offset?: number, limit?: number } = {}) { return request<Window>("GET", `/api/v1/runs/${encodeURIComponent(run)}/window`, undefined, query) },
  pair(body: Pairing) { return request<Session>("POST", `/api/v1/session`, body) },
  count_tokens(body: TextRequest) { return request<Record<string, number>>("POST", `/api/v1/token-count`, body) },
}
