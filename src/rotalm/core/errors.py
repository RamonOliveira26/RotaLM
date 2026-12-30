import json
from logging.handlers import RotatingFileHandler
import logging
from pathlib import Path

from .identity import new_id

# Mensagens estáticas. Nenhum valor da entrada atravessa esta fronteira.
ERRORS = {
    "MODEL": (
        3,
        "warning",
        "Modelo incompleto.",
        "Execute rotalm model prepare --profile granite-cpu.",
    ),
    "ADAPTER": (
        4,
        "error",
        "Versão incompatível com o adaptador.",
        "Reinstale o perfil com uv.lock.",
    ),
    "CONFIG": (
        2,
        "error",
        "Configuração inválida.",
        "Confira os argumentos e o perfil.",
    ),
    "RESOURCE": (3, "warning", "Recurso indisponível.", "Execute rotalm doctor."),
    "INTEGRITY": (
        4,
        "error",
        "Falha de integridade.",
        "Verifique o manifesto e restaure uma cópia.",
    ),
    "INTERNAL": (1, "error", "Falha interna.", "Consulte o registro local com o ID."),
    "CANCEL": (130, "info", "Operação cancelada.", "Inicie uma nova tentativa."),
}


class DomainError(Exception):
    def __init__(self, code: str, *, private: object = None) -> None:
        self.code = code if code in ERRORS else "INTERNAL"
        self.private = private
        self.correlation = new_id()
        self.status, self.severity, self.message, self.action = ERRORS[self.code]
        super().__init__(self.message)

    def public(self) -> dict[str, str]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "action": self.action,
            "id": self.correlation,
        }

    def record(self, directory: Path, limit: int = 262144) -> None:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            directory / "errors.log", maxBytes=limit, backupCount=3, encoding="utf-8"
        )
        try:
            payload = json.dumps(self.public(), ensure_ascii=False)
            handler.handle(
                logging.LogRecord("rotalm", logging.ERROR, "", 0, payload, (), None)
            )
        finally:
            handler.close()
