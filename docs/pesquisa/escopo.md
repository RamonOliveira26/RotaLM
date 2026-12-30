# Pergunta experimental

Dado o texto disponível, o prefixo observado, a camada e o instante, quais especialistas vale antecipar, manter e multiplicar sob limite de memória? Busca estima demanda, residência aloca bytes e seleção altera o conjunto de produtos. Acertos por si só não demonstram economia.

| Hipótese | Tratamento contra controle | Desfecho | Confusores a controlar | Evidência contrária |
| --- | --- | --- | --- | --- |
| H1 | Pré-carga contextual iniciada antes do prefill contra LRU sob demanda | TTFT entre aceitação e emissão, incluindo busca e cópias | Fila, cache de páginas, aquecimento, KV, orçamento e threads | Aumento consistente do TTFT ou perda de equivalência |
| H2 | Subconjunto por massa e contexto contra despacho top-K integral no mesmo motor | TPOT para pelo menos dois tokens e diferença de qualidade | Comprimento, fim de sequência, precisão, classe e trajetória | Piora consistente do TPOT ou perda comprovada além de 2 pontos em 100 |
| H3 exploratória | Índice invertido contra varredura exata dos mesmos perfis | Custo total por consulta com construção amortizada e fidelidade dos vizinhos | Número de consultas, esparsidade, custo de atualização e empates | Nenhum ponto de equilíbrio ou vizinhos incorretos |

Só texto e estatísticas de calibração podem orientar a primeira busca. Uma decisão após o primeiro token só entra na análise de decode. Uma busca perfeita de 4 ms em série que evita 3 ms de espera acrescenta 1 ms ao caminho crítico. Estes valores são um exemplo aritmético.

## Ensaio de desenvolvimento

Peça em português para mudar uma reunião para quinta às 14h e depois gerar uma função Python que preserve a ordem da primeira ocorrência. Confira requisitos da mensagem e, por inspeção, a saída da lista de teste. Nunca execute a resposta. Compare IDs por camada e posição, bytes, pares multiplicados, latências e rubricas. Use geração livre e um ensaio separado de trajetória fixa. Mantenha variantes relacionadas na mesma família. Rótulos reais são diagnóstico privilegiado. Separe calibração, validação e teste por família antes da análise.

Alterne AB e BA com lote unitário, mesmas entradas, pesos, precisão, KV, kernels e limite. Separe frio e aquecido. Registre dois aquecimentos fora da análise e cinco repetições por par como ponto inicial. Congele amostra e margens antes do teste. Agregue repetições por prompt e reamostre famílias pareadas. Para eficácia, proponha limite inferior do IC95% de ganho acima de 5% e, em H2, de qualidade acima de −2 pontos. Intervalos indecisos deixam a hipótese inconclusiva.

Avalie correção por rotas, tokens e tolerância prévia de logits no modo exato. Reporte aplicabilidade apenas no dispositivo e orçamento medidos. Originalidade requer confronto com literatura e adaptações documentadas. Mesmo com correção, uma estratégia mais lenta recomenda o controle e delimita quando o custo da busca supera o benefício. Veja a [matriz](matriz.md).
