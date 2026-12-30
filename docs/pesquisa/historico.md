# Histórico incremental

Instancie History por pedido e capture snapshot antes de agir. Observe somente grupos já revelados em ordem de posição e camada. Reordene o prefill por posição para replay. Em execução ao vivo mantenha o corte real de disponibilidade. A coordenada de especialista é (3 × camada + fase) × E + ID, com fases entrada, prefill e decode numeradas desde zero.

O estado decai por distância de posições. As transições temporais exigem distância igual ao horizonte e as de camada, a mesma posição. Guarde até limit transições e horizon + 1 posições. Uma mudança explícita de tarefa reduz frequências a 10% antes do decaimento normal, descarta transições e marca a causa. Use reset antes de reutilizar uma instância.
