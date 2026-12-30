# Traços v1

Use raw(path) para JSONL UTF-8 terminado por nova linha ou IPC Arrow. Use local(db, run, manifest) para artefatos da CLI. Ambos alimentam ordered(rows, layout), que valida e ordena a chave de execução, requisição, fase, passo, posição e camada em SQLite temporário com cache de 2 MiB. O arquivo de trabalho cresce com a entrada. JSONL admite até 1 MiB por linha. O leitor Arrow mapeia o arquivo e materializa fatias de 256 registros por padrão. Use write com a saída canônica e summary para contar rotas e demandas.

O manifesto declara Layout(layers, experts, complete, weighted, positions, first). Marque weighted=False somente para fontes sem coeficientes. Para detectar perdas nas pontas de uma captura completa informe positions e first. Campos nulos permanecem ausentes no dicionário canônico. Telemetria ausente ganha motivo explícito. Bytes estimados não são tráfego físico. O caso manual usa Layout(1, 4, positions=4, first=12).
