# Identidade e diagnóstico

Use new_id para tentativas independentes. Aplique fingerprint ao model_dump da configuração e versões de dados, após converter tamanhos e intervalos por quantity em bytes e nanossegundos. Registre revision com a raiz do projeto e versões de dados. Derive sementes por componente com derive(seed, nome). Use Clock.stamp para auditoria em UTC. Só subtraia amostras monotônicas no mesmo processo.

Códigos de saída CLI são 0 para sucesso, 1 para falha interna, 2 para uso ou configuração, 3 para recurso ausente, 4 para integridade e 130 para cancelamento. Capture DomainError e exponha apenas public(). record grava JSON local com três arquivos rotacionados. Detalhes optativos permanecem em memória.
