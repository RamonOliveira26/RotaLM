# Banco RotaLM v1

Banco original do projeto, sem validação externa. Use tasks() para consultar o enunciado e a chave separada e partition(17) para separar 6, 2 e 2 famílias de cada categoria. A segunda variante acrescenta uma instrução de concisão. Não envie chave, identificador ou nota ao modelo. A revisão de pares semelhantes fica disponível em Split.review. Os dois exemplos de orientação são públicos e já vistos no diagnóstico. Retire essas famílias de qualquer teste confirmatório.

A rubrica fixa a nota automática de 0 a 100 pela proporção de verificações satisfeitas. Resposta vazia ou formato obrigatório inválido recebe zero. O avaliador de qualidade deve distinguir ausência por falha de uma resposta vazia efetivamente entregue.

- Matemática e leitura de Python pedem dois números. Cada posição vale 50 pontos, com vírgula ou ponto decimal e tolerância absoluta de 0,000001.
- Transformação exige um único objeto JSON com as chaves exatas, únicas. Valor e tipo corretos de cada campo valem 50 pontos.
- Redação, resumo e pedidos mistos verificam fragmentos obrigatórios com o mesmo peso por fragmento. Normalizamos caixa e espaços. Os limites são 70 e 35 palavras em redação e resumo. Os fragmentos são indicadores lexicais que podem perder sinônimos e aceitar negações. Revise afirmações contraditórias, acréscimos, fluência e adequação em separado.
- Em mixed-00 cabeçalho compatível, presença de retorno, ausência de importações e resultado esperado escrito valem 25 pontos cada. A análise usa AST sem executar a resposta e não prova a semântica. O revisor humano deve conferir preservação da ordem, eliminação de duplicatas, entrada vazia e ausência de efeitos indesejados.

Congele a revisão do banco antes de obter respostas. Questões com mais de uma leitura defensável devem ser marcadas para revisão, com justificativa e nova revisão antes de uma nova campanha.
