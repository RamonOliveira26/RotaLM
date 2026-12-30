# Conferência do piloto

Selecione a raiz privada com ROTALM_STATE e execute `python -m pytest tests/regression/test_pilot.py -qs --with-slow`. Os valores históricos existem somente como expectativas de teste. Sem Parquet o controle pequeno é executado e a comparação histórica fica pendente.

A recontagem usa Counter por camada, subtração do pedido e OrderedDict para a fila. O caminho principal usa contagem vetorizada e a simulação das janelas. A comparação é por pedido antes de agregar. Uma diferença informa o primeiro pedido e a capacidade. Para localizar mudanças de ordem nos dados use first_difference com duas amostras alinhadas. A tupla mostra pedido, posição original, camada, índice dentro do grupo e IDs antes e depois.
