"""Referência gulosa de lote unitário com o cache da classe GraniteMoe."""

from collections.abc import Iterator, Sequence
from importlib import import_module
from typing import Any
import psutil

from rotalm.core.hardware import granite
from rotalm.core.errors import DomainError
from rotalm.model.backend import (
    Capabilities,
    GenerationRequest,
    LayerSpec,
    ModelSpec,
    OutputEvent,
    inspect,
)
from rotalm.model.miniature import tiny_granite
from rotalm.model.registry import REVISION, state_root, verify


class Native:
    capabilities = Capabilities(generate=True)

    def __init__(
        self,
        *,
        miniature: bool = False,
        cache: bool = True,
        eos: Sequence[int] | None = None,
        device: str = "cpu",
        precision: str = "fp32",
    ) -> None:
        if device != "cpu" or precision != "fp32":
            raise DomainError("CONFIG")
        self.miniature = miniature
        self.cache = cache
        self.device = device
        self.precision = precision
        self.eos = eos
        self.model: Any = None
        self.torch: Any = None
        self.spec: ModelSpec | None = None
        self.past: Any = None
        self.request: GenerationRequest | None = None
        self.generated: list[int] = []
        self.cancelled = False

    def inspect(self) -> ModelSpec:
        if self.miniature:
            return ModelSpec(
                "synthetic-granite-17",
                16,
                32,
                64,
                tuple(LayerSpec(i, "fused", False, 4, 2) for i in range(2)),
                False,
                20,
            )
        return inspect(state_root() / REVISION)

    def open(self) -> None:
        if self.model is not None:
            raise DomainError("CONFIG")
        if not self.miniature:
            verify(state_root())
        self.spec = self.inspect()
        if (
            not self.miniature
            and psutil.virtual_memory().available < granite()["total"]
        ):
            raise DomainError("RESOURCE")
        torch = self.torch = import_module("torch")
        if self.miniature:
            model = tiny_granite()
        else:
            cls = import_module("transformers").GraniteMoeForCausalLM
            model = cls.from_pretrained(
                state_root() / REVISION,
                local_files_only=True,
                trust_remote_code=False,
                use_safetensors=True,
                torch_dtype=torch.float32,
                attn_implementation="eager",
            )
        self.model = model.to(device=self.device, dtype=torch.float32).eval()
        if self.eos is None:
            value = model.generation_config.eos_token_id
            self.eos = tuple(value if isinstance(value, list) else [value])
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True
        self.past = None

    def finish(self) -> None:
        self.past = None
        self.generated.clear()
        self.request = None

    def close(self) -> None:
        self.finish()
        self.model = None
        self.torch = None

    def prefill(self, request: GenerationRequest) -> OutputEvent:
        if self.model is None or self.spec is None or self.request is not None:
            raise DomainError("CONFIG")
        self.capabilities.validate(request, self.spec)
        if self.cache:
            self.past = import_module("transformers.cache_utils").DynamicCache()
        self.request = request
        self.cancelled = False
        return self.step()

    def step(self) -> OutputEvent:
        req = self.request
        if req is None:
            raise DomainError("CONFIG")
        n = len(self.generated)
        if self.cancelled:
            self.finish()
            return OutputEvent(n, None, "cancelled")
        torch = self.torch
        prefix = req.tokens + tuple(self.generated)
        start = len(prefix) - 1 if self.cache and n else 0
        try:
            with torch.inference_mode():
                positions = torch.arange(start, len(prefix), device=self.device)
                result = self.model(
                    input_ids=torch.tensor(
                        [prefix[start:]], device=self.device, dtype=torch.long
                    ),
                    attention_mask=torch.ones(
                        (1, len(prefix)), device=self.device, dtype=torch.long
                    ),
                    position_ids=positions.unsqueeze(0),
                    cache_position=positions,
                    past_key_values=self.past,
                    use_cache=self.cache,
                    return_dict=True,
                )
                logits = result.logits[0, -1]
                if not torch.isfinite(logits).all():
                    raise DomainError("INTEGRITY")
                token = int(logits.argmax().item())
                self.past = result.past_key_values if self.cache else None
                if self.cache and self.past.get_seq_length() != len(prefix):
                    raise DomainError("INTEGRITY")
            if self.cancelled:
                self.finish()
                return OutputEvent(n, None, "cancelled")
            self.generated.append(token)
            if token in (self.eos or ()):
                self.finish()
                return OutputEvent(n, token, "eos")
            if n + 1 == req.max_new_tokens:
                self.finish()
                return OutputEvent(n, token, "length")
            return OutputEvent(n, token)
        except BaseException:
            self.finish()
            raise

    def stream(self, request: GenerationRequest) -> Iterator[OutputEvent]:
        event = self.prefill(request)
        try:
            while True:
                yield event
                if event.reason:
                    break
                event = self.step()
        finally:
            self.finish()


class Decoder:
    """Retém fragmentos UTF-8 até haver um prefixo estável."""

    def __init__(self, tokenizer: Any) -> None:
        self.tokenizer = tokenizer
        self.tokens: list[int] = []
        self.text = ""

    def push(self, token: int, final: bool = False) -> str:
        self.tokens.append(token)
        value = str(
            self.tokenizer.decode(
                self.tokens,
                skip_special_tokens=True,
                clean_up_tokenization_spaces=False,
            )
        )
        if not final:
            value = value.rstrip("\ufffd")
        if not value.startswith(self.text):
            raise DomainError("INTEGRITY")
        delta = value[len(self.text) :]
        self.text = value
        return delta
