"""Gerador interno v1 fixado no repositório. Sem resolução de referências externas."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from fastapi.routing import APIRoute
from rotalm.api.app import create_app
from rotalm.api.events import Message

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "src/rotalm/api/openapi"
CLIENT = ROOT / "web/src/api/client.ts"
Schema = dict[str, Any]


def typ(s: Schema) -> str:
    if "$ref" in s:
        return str(s["$ref"]).split("/")[-1].replace("-", "_")
    if "const" in s:
        return json.dumps(s["const"])
    if "enum" in s:
        return " | ".join(map(json.dumps, s["enum"]))
    if "anyOf" in s:
        return " | ".join(typ(v) for v in s["anyOf"])
    if s.get("type") == "array":
        return "Array<" + typ(s["items"]) + ">"
    if "properties" in s:
        fields = [
            f"{json.dumps(k)}{'' if k in s.get('required', []) else '?'}: {typ(v)}"
            for k, v in sorted(s["properties"].items())
        ]
        return "{ " + ", ".join(fields) + " }"
    if s.get("type") == "object":
        extra = s.get("additionalProperties")
        return (
            "Record<string, "
            + (typ(extra) if isinstance(extra, dict) else "unknown")
            + ">"
        )
    return {
        "integer": "number",
        "number": "number",
        "string": "string",
        "null": "null",
        "boolean": "boolean",
    }.get(str(s.get("type")), "unknown")


def generate(doc: Schema, event: Schema) -> str:
    types = [
        "// RotaLM v1 • gere com python scripts/client.py",
        "export type StreamEvent = " + typ(event),
    ]
    for name, item in sorted(doc["components"]["schemas"].items()):
        types.append("export type " + name.replace("-", "_") + " = " + typ(item))
    functions = []
    for path, verbs in sorted(doc["paths"].items()):
        for verb, op in sorted(verbs.items()):
            fn = op["operationId"]
            args = []
            query = []
            url = path
            for p in op.get("parameters", []):
                name = p["name"]
                if p["in"] == "path":
                    args.append(name + ": string")
                    url = url.replace(
                        "{" + name + "}", "${encodeURIComponent(" + name + ")}"
                    )
                if p["in"] == "query":
                    query.append(name + "?: " + typ(p["schema"]))
            if query:
                args.append("query: { " + ", ".join(query) + " } = {}")
            body = op.get("requestBody", {}).get("content", {}).get("application/json")
            if body:
                args.append("body: " + typ(body["schema"]))
            success = next(v for k, v in op["responses"].items() if k.startswith("2"))
            content = success.get("content", {})
            signature = fn + "(" + ", ".join(args) + ")"
            if "text/event-stream" in content:
                functions.append(
                    "  " + signature + " { return new EventSource(`" + url + "`) },"
                )
                continue
            response = typ(content.get("application/json", {}).get("schema", {}))
            functions.append(
                "  "
                + signature
                + " { return request<"
                + response
                + '>("'
                + verb.upper()
                + '", `'
                + url
                + "`"
                + (", body" if body else ", undefined")
                + (", query" if query else "")
                + ") },"
            )
    support = """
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

export const api = {"""
    return "\n".join([*types, support, *functions, "}", ""])


def spec() -> Schema:
    with TemporaryDirectory() as tmp:
        app = create_app(Path(tmp), workers=False)
        doc = app.openapi()
        for route in app.routes:
            if isinstance(route, APIRoute):
                for verb in route.methods or ():
                    if route.path in doc["paths"]:
                        doc["paths"][route.path][verb.lower()]["operationId"] = (
                            route.operation_id or route.name
                        )
    parts = doc["components"]
    parts["securitySchemes"] = {
        "local": {"type": "apiKey", "in": "cookie", "name": "rotalm"}
    }
    parts["schemas"]["Problem"] = {
        "type": "object",
        "required": ["code", "message", "id", "action", "severity"],
        "properties": {
            k: {"type": "string"}
            for k in ("code", "message", "id", "action", "severity")
        },
    }
    seen = set()
    for path, verbs in doc["paths"].items():
        for op in verbs.values():
            name = op["operationId"]
            if name in seen:
                raise ValueError(name)
            seen.add(name)
            if not path.endswith(("/session", "/health")):
                op["security"] = [{"local": []}]
            for code in ("400", "401", "403", "404", "409", "413", "422", "429", "503"):
                op["responses"][code] = {"$ref": "#/components/responses/Problem"}
    parts["responses"] = {
        "Problem": {
            "description": "Erro local sanitizado",
            "content": {
                "application/json": {
                    "schema": {"$ref": "#/components/schemas/Problem"},
                    "example": {
                        "code": "CONFIG",
                        "message": "Configuração inválida.",
                        "action": "Confira os argumentos e o perfil.",
                        "severity": "error",
                        "id": "exemplo",
                    },
                }
            },
        }
    }
    for name in ("HTTPValidationError", "ValidationError"):
        parts["schemas"].pop(name, None)
    return doc


def compatible(old: Schema, new: Schema) -> bool:
    for path, ops in old["paths"].items():
        for verb, op in ops.items():
            if new["paths"].get(path, {}).get(verb) != op:
                return False
    for k, v in old["components"].items():
        for name, value in v.items():
            if new["components"].get(k, {}).get(name) != value:
                return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    doc = spec()
    event = Message.model_json_schema()

    def encode(s: Schema) -> str:
        return json.dumps(s, ensure_ascii=False, sort_keys=True, indent=2) + "\n"

    for path, text in [
        (SPEC / "v1.json", encode(doc)),
        (SPEC / "events-v1.json", encode(event)),
        (CLIENT, generate(doc, event)),
    ]:
        if path.exists() and path.read_bytes() == text.encode():
            continue
        if check:
            raise SystemExit(f"Contrato divergente: {path.name}")
        if (
            path.name == "v1.json"
            and path.exists()
            and not compatible(json.loads(path.read_bytes()), doc)
        ):
            raise SystemExit("Mudança incompatível. Versione o contrato.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())


if __name__ == "__main__":
    main()
