# Referência nativa

Use Native(miniature=True) de rotalm.runtime.native para validar a geração gulosa na miniatura. Abra o motor com open, consuma stream de uma GenerationRequest e garanta close em finally. O modo padrão verifica o snapshot e a RAM antes de carregar a revisão completa. O backend suporta CPU FP32 e lote 1. A variante cache=False recalcula o prefixo inteiro para auditoria.

O primeiro token sai do prefill. Passos seguintes usam somente o último token quando KV está ativo. Máscara cobre o prefixo total, posições são absolutas e o término pode ser eos, length ou cancelled. Decoder retém fragmentos Unicode incompletos e não aplica limpeza de espaços. Não compartilhe um motor entre pedidos simultâneos.

No perfil CPU com dev, rode `python -m pytest -q tests/test_native.py --with-model -rs`. A rotina de controle usa GenerationConfig explícita e sem amostragem.
