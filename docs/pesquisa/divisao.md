# Partições experimentais

Registre a família comum a traduções e paráfrases antes de observar os resultados. Forneça pares Item e texto a split com semente explícita. O digest de Item é fingerprint(normalize(texto)). Use IDs opacos em todos os metadados. Duplicatas exatas são recusadas. Revise localmente os pares review com similaridade de sequência de pelo menos 0,88 antes de congelar. Essa triagem não identifica toda equivalência semântica.

A seleção per_class limita famílias inteiras por classe. Em cada classe reserve para teste e validação um quinto arredondado para baixo, com mínimo de uma família em cada. São necessárias pelo menos três. Split.save cria um manifesto novo sem texto. allow_training protege a construção do índice. A exclusão individual histórica do E1 é exploratória e fica fora deste protocolo.
