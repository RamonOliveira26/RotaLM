# Rastreamento de rotas

Use `with observe(model, sink, limit=128)` de rotalm.runtime.trace ao consumir um único stream incremental com KV ativo. sink recebe tuplas imutáveis. Inclua include_logits=True apenas em diagnóstico. A instrumentação transfere sinais para CPU e altera o custo.

A captura lê a permutação, índices dos tokens, contagens, coeficientes e logits produzidos pelo próprio GraniteMoeTopKGating. Repita cada ID de especialista conforme sua contagem e desfaça a permutação para recuperar a ordem original. Cada grupo deve possuir K IDs distintos, pesos finitos não negativos e soma unitária em FP32. Não há novo roteamento.

A máscara exclui padding. A última posição válida do prefill produz a saída zero e cada passo de decode processa o token recém-emitido. Assim L entradas e N saídas processam L+N−1 posições por camada. O token final não provoca um passo adicional. output_index fica ausente nas outras posições do prefill. Nenhum texto é capturado.
