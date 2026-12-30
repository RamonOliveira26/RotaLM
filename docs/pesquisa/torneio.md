# Torneio em replay

Use tournament em uma camada de decode por vez. Passe o manifesto e somente os Trial de calibração e validação. A assinatura junta sinal textual por regras e prefixo de ativações. A calibração constrói rankings e perfis. A validação compara os mesmos pedidos, reiniciando a memória a cada combinação de política, limite P e cenário. A opção declared usa classe privilegiada e não pode vencer. fixed e warm usam classe estimada com recuo ao global. A lista fixa desvia faltas sem alterar residentes. No cenário atrasado a cópia ocupa vaga mas só fica pronta ao fim do grupo. Uma demanda coincidente espera e não dispara segunda carga.

A grade padrão de P é 0, 1 e 2. Para ambos os cenários juntos, rejeite mais de 125% das cargas LRU. Maximize acertos prontos menos custo fixo por busca e penalidade por cópia antecipada em unidades simuladas de 1 ms por acerto. Desempate por menos cargas, menor P e nome. O orçamento igual por cópia é de 64 bytes lógicos. O perfil de custos é sintético. Não consulte quando o custo fixo já alcança 1 ms neste controle conservador. cost_ns é o tempo observado para a decisão local. Não use esse tempo como ganho de inferência.

Use freeze para salvar um relatório novo com hash. results contém degradação em acertos contra LRU e elegibilidade. rows explica os descartes por condição. Não há abertura dos dados finais.
