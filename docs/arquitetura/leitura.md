# Leitura sob demanda

Use WeightStore.open com pasta do mapa, origem e identidade confiável. O construtor direto requer Pack já validado. Em um bloco with, get transfere um bloco para bytearray próprio. read_into recebe chave, destino contíguo gravável e limite em bytes, retornando a quantidade após validação. Descarte o destino em caso de falha. Nunca retenha views do checkpoint.

O leitor serializa acesso a um único descritor, sem buffer de arquivo de usuário. stats distingue chamadas completas, bytes lógicos inclusive tentativas parciais, alocações de get e descritores ativos. O cache do sistema operacional pode servir parte ou toda a leitura. Bytes físicos permanecem ausentes. Conversão e cópia para tensor são operações posteriores. WholeReference carrega uma cópia integral apenas para controle.
