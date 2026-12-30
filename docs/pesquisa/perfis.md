# Listas fixas no piloto

Construa Profiles com as amostras da mesma revisão e o domínio de especialistas. Use fixed(prompt, capacidade, tipo). O tipo global exclui o próprio pedido. task_diagnostic também restringe às outras entradas da tarefa verdadeira, um sinal privilegiado. Sem outro exemplo, a comparação é indefinida. Frequências contam inclusões por camada e o desempate favorece ID menor.

O ranking permanece fixo. Cada falta demanda uma cópia temporária fora da lista e não altera as próximas decisões. A conta histórica usa hits / demands. A contabilidade de cargas soma initial e misses. Para converter em bytes estime cada transferência pelo tamanho do respectivo especialista e contabilize buffers de desvio separadamente.

oracle_analysis usa todo o próprio pedido para maximizar cobertura estática. Serve apenas à análise. Pode perder para uma política dinâmica quando a localidade muda dentro do pedido.
