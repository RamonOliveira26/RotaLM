# Controles de residência

Use `Paged(..., control=Residency("fixed", ((0, 1),)))` ou `Dispatcher(store, pool, control)`. O modo lru é padrão. Mantenha o mesmo Pool (limite, alinhamento, partição e vagas) em processos novos por variante. A carga inicial de fixed e full fica em initial_bytes. A lista fixa precisa deixar espaço para a maior falta e conversão em cada partição incompleta. O modo none descarta após a multiplicação agrupada. Full exige espaço para todas as projeções.

O registro events contém uma fotografia por camada e chamada. Consultamos os pares antes da atualização. Protegemos acertos simultâneos no LRU quando o grupo cabe. Para uniões maiores que a capacidade, percorremos grupos por ID como o kernel original, reutilizando vagas inclusive de acertos ainda não executados. Atualizamos a ordem final dos sobreviventes pelo roteador. Uma releitura conta mesmo se houve acerto lógico. Cada cópia pode servir vários tokens de prefill.

O leitor mede arquivo para RAM, inclusive leituras vindas do cache de páginas do sistema. RSS, paginação do processo e tráfego físico do SSD precisam de observação independente. DeviceTransfer é uma interface separada para cópias do host ao acelerador.
