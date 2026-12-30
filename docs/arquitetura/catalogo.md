# Catálogo local v1

Abra `Catalog(Path.home() / ".rotalm")` num diretório exclusivo do operador. Na inicialização exclusiva antes de aceitar trabalhos, chame recover para colocar sobras em quarentena. Revise arquivos .orphan separadamente. A quota padrão de 64 MiB cobre artefatos publicados, excluindo staging e quarentena. O sistema recusa excesso e preserva resultados anteriores.

Use create e transition para passar por preparing, running, finalizing e succeeded. Para falha informe um motivo categórico. Uma repetição usa create com o ID anterior fechado. Publique apenas bytes de pesquisa autorizados por publish durante execução ou finalização. Não passe texto de usuário. manifest lista tamanhos e SHA-256, read confere cada leitura.

Use backup com destino novo. Reabra a cópia com Catalog. A cópia SQLite inclui WAL consolidado e referencia arquivos imutáveis copiados após o snapshot. Descarte somente por escolha explícita.

# Descoberta local

Use `rotalm catalog` ou GET em /api/v1/models, datasets, indices e policies. Avance com after igual ao campo next e limit de 1 a 100. A CLI lista a primeira página e as capacidades do instante. installed indica presença local, a integridade é conferida no preparo e antes de usar. Os índices indicam algoritmos para a calibração contextual.

Registre com `rotalm model prepare --local pasta` ou `rotalm catalog --register-e1 arquivo.parquet`. A cópia validada vai ao diretório de estado. POST em /api/v1/prepare aceita apenas resource granite-cpu ou sage-e1 e key de idempotência. Acompanhe o ID na fila de execução.

Envie um arquivo JSON de até 4096 bytes a POST /api/v1/policies com Content-Type application/json, por exemplo `{"schema_version":1,"policy":"fifo","capacity":4}`. Só são aceitas configurações da sequência manual. A identidade pelo conteúdo evita duplicação. DELETE em policies/ID preserva configurações usadas e os recursos fixos.
