# Catálogo local v1

Abra `Catalog(Path.home() / ".rotalm")` num diretório exclusivo do operador. Na inicialização exclusiva antes de aceitar trabalhos, chame recover para colocar sobras em quarentena. Revise arquivos .orphan separadamente. A quota padrão de 64 MiB cobre artefatos publicados, excluindo staging e quarentena. O sistema recusa excesso e preserva resultados anteriores.

Use create e transition para passar por preparing, running, finalizing e succeeded. Para falha informe um motivo categórico. Uma repetição usa create com o ID anterior fechado. Publique apenas bytes de pesquisa autorizados por publish durante execução ou finalização. Não passe texto de usuário. manifest lista tamanhos e SHA-256, read confere cada leitura.

Use backup com destino novo. Reabra a cópia com Catalog. A cópia SQLite inclui WAL consolidado e referencia arquivos imutáveis copiados após o snapshot. Descarte somente por escolha explícita.
