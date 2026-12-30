# Decisão condicionada

Use Gate com a revisão do pacote e uma FrozenTable restaurada pelo hash esperado. Cada regra deve registrar suporte de calibração, tarefa, faixa de confiança, fase, conjunto de camadas e τ efetivo. A borda inferior é inclusiva. A superior só é inclusiva em 1. Faixas conflitantes e suporte insuficiente impedem o congelamento.

Em execução conditional, τ vem da regra identificada. Em mass vale o τ fixo da solicitação. Em full as escolhas originais permanecem intactas. Para K unitário não há corte. O modo condicionado exige uma única tarefa conhecida, entropia dividida por log K abaixo ou igual ao limite e diferença mínima entre frações normalizadas no corte. Sem regra aplicável mantenha K. Registre elapsed_ns e full_rate após o ensaio. O classificador recebe apenas a entrada.
