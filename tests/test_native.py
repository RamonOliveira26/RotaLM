from importlib.util import find_spec
import psutil
import pytest
from rotalm.cli.doctor import granite
from rotalm.core.errors import DomainError
from rotalm.model.backend import GenerationRequest
from rotalm.model.miniature import INPUT
from rotalm.runtime.native import Decoder, Native


def test_unicode():
    class Tok:
        def decode(self, tokens, **kwargs):
            return bytes(tokens).decode("utf8", "replace")

    decoder = Decoder(Tok())
    assert "".join(decoder.push(token) for token in "avó🌿".encode()) == "avó🌿"
    with pytest.raises(DomainError):
        Native(precision="bf16")


def parity(backend, req):
    import torch
    from transformers import GenerationConfig

    expected = []
    for use_cache in [True, False]:
        backend.cache = use_cache
        actual = list(backend.stream(req))
        assert backend.past is None and backend.request is None
        with torch.inference_mode():
            native = backend.model.generate(
                input_ids=torch.tensor([req.tokens]),
                attention_mask=torch.ones(1, len(req.tokens), dtype=torch.long),
                generation_config=GenerationConfig(
                    max_new_tokens=req.max_new_tokens,
                    do_sample=False,
                    num_beams=1,
                    use_cache=use_cache,
                    pad_token_id=0,
                    bos_token_id=backend.model.config.bos_token_id,
                    eos_token_id=list(backend.eos) if backend.eos else None,
                ),
                use_model_defaults=False,
            )
        ids = native[0, len(req.tokens) :].tolist()
        assert [event.token for event in actual] == ids
        if expected:
            assert ids == expected
        expected = ids
    return expected


@pytest.mark.skipif(find_spec("torch") is None, reason="requer perfil CPU")
def test_native():
    engine = Native(miniature=True, eos=())
    engine.open()
    try:
        req = GenerationRequest(INPUT, 5)
        ids = parity(engine, req)
        assert len(ids) == 5
        engine.cache = True
        assert engine.prefill(GenerationRequest(INPUT, 1)).reason == "length"
        engine.eos = (ids[0], (ids[0] + 1) % 32)
        assert engine.prefill(req).reason == "eos"
        engine.eos = ()
        engine.prefill(req)
        assert engine.past.get_seq_length() == 4
        engine.cancel()
        assert engine.step().reason == "cancelled" and engine.past is None
        assert engine.prefill(GenerationRequest((1,) * 63, 1)).reason == "length"
        with pytest.raises(DomainError):
            engine.prefill(GenerationRequest((1,) * 64, 1))
    finally:
        engine.close()
    assert engine.model is None


@pytest.mark.model
def test_live():
    if psutil.virtual_memory().available < granite()["total"]:
        pytest.skip("RAM disponível abaixo do orçamento FP32")
    from rotalm.model.tokenize import encode, EXAMPLES, local_tokenizer

    engine = Native()
    engine.open()
    try:
        tokens = encode(local_tokenizer(), EXAMPLES["email-pt"]).tokens
        assert parity(engine, GenerationRequest(tokens, 3))
    finally:
        engine.close()
