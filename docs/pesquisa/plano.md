# Planejamento de pré-carga

Passe ao Planner uma previsão já observada e custos calibrados para alvo e plataforma. O [controle sintético](../../examples/costs-synthetic.json) usa milissegundos fictícios apenas para testes. A espera evitável é limitada à duração da cópia e deve refletir a sobreposição possível. Desconte desperdício ponderado, expulsão e custo incremental por item. Ordene por benefício por byte e desconte o custo fixo da consulta uma vez no conjunto. Sem calibração não antecipe.

available representa espaço admissível já descontadas as reservas, incluindo somente vítimas liberáveis. O custo de uma vítima quente deve ser informado em eviction_ms. O prazo é relativo e supõe uma vaga simultânea por cópia, sem fila adicional. Passe as cópias em voo e o tráfego já consumido no passo. Acima de 75% de desperdício observado, feedback suspende as duas decisões seguintes. Não envie informação futura ao planejador.
