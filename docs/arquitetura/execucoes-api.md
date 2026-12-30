# Execuções locais

POST /api/v1/runs com `{"key":"demo-1","capacity":2}` retorna 202 e Location. Use GET no endereço ou liste por state, operation, before e limit. POST em /cancel solicita interrupção. Sair da página mantém a execução. POST em /retry com nova key vincula outra tentativa ao ID encerrado. Só resultados concluídos têm um ID de resultado.

A sequência manual usa políticas cadastradas. sage-e1 requer preparo e LRU. Para geração nativa use policy native e resource mini ou granite-cpu. Só Granite recebe example público ou text. O texto é entregue ao filho por memória e expira na saída, cancelamento ou reinício. Reenvie uma entrada privada manualmente. A identidade da solicitação incorpora um resumo do conteúdo.

POST /api/v1/campaigns/plan recebe um Study piloto com os dois exemplos públicos. Confira as condições do controle e bloqueios. Confirme em /api/v1/campaigns com study, sha256 da prévia e key. Uma tentativa incompleta reutiliza os pares válidos do mesmo plano. As campanhas de confirmação têm protocolo próprio pela CLI.

O worker verifica cancelamento no processamento das camadas e tokens. As unidades de campanha são interrompidas pelo controlador. Após três segundos sem resposta o supervisor encerra a árvore isolada inclusive leituras pendentes, sem promover artefatos parciais.
