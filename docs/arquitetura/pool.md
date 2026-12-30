# Reserva por bloco

Pool(limit, slots) compartilha o teto global. Com layers, divida os bytes igualmente entre camadas e limite slots em cada camada. Cada vaga inclui as projeções do especialista. O custo contabiliza arredondamento ao múltiplo de 64 por padrão e reservas de staging e temporários da cópia. Esse alinhamento é de tamanho. O endereço base depende do alocador. Pesos comuns, cache KV, estados de ativação, acumulador e objetos Python ficam fora desse teto e precisam de conta separada.

Use acquire em with. O carregador recebe o destino e o staging. Leituras concorrentes da mesma chave aguardam a publicação. Reservas especulativas não avançam diante de demanda em espera. Em pressão sem vítima liberável, retorne RESOURCE para o chamador adiar ou repartir o trabalho. Se houver falha ou cancelamento, o bloco não será publicado. Não guarde views derivadas depois do empréstimo. discard recusa entradas protegidas ou em uso.
