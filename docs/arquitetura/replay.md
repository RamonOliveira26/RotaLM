# Reprodução causal

Passe o iterador canônico para Replay(Budget(slots=2)).run ou defina size_bytes e uma função de tamanho por camada e especialista. Cada mudança de requisição zera a residência. O relógio lógico aumenta uma vez por grupo e identifica cargas somente dentro da execução. Os bytes são estimativas lógicas. Limites são por camada.

A previsão recebe apenas a fotografia anterior e até 64 grupos passados da mesma camada. A consulta considera o grupo inteiro antes de atualizar a recência. Pesos grandes demais são recusados salvo bypass explícito. Reservas não são acertos prontos.

No controle manual, consultar o passo 2 antes de incorporar o passo 1 produziria um único acerto em lugar de dois. O estado final correto da capacidade dois é 3 seguido por 0.

O campo policy admite lru, lfu, fifo, random e none. Passe policy e seed para Replay. LRU atualiza pela ordem de demanda. LFU conserva contadores até a troca de requisição, inclusive após expulsão, e desempata por recência e ID. FIFO mantém a ordem de inserção. A aleatória usa uma semente derivada do ID de pedido. none registra toda demanda sem reter. Entradas protegidas não podem ser vítimas. Reservas ocupam espaço e, sob demanda, produzem espera sem nova carga. used_slots e used_bytes incluem reservas.
