# Cinco minutos de demonstração

Prepare o [kit](instalacao.md) e teste a máquina antes da sessão. Use somente os exemplos públicos. A página local e a saída do terminal mostram os dados da versão em uso. Não há capturas estáticas para confundir com uma execução atual.

| Tempo | Ação | O que observar |
|---|---|---|
| 0–1 min | Abrir o endereço do terminal, parear e consultar o diagnóstico | Memória livre, perfil e origem dos dados. Declarar se esta sessão é offline |
| 1–2 min | Abrir o laboratório e selecionar e-mail | O pedido transfere a reunião para quinta às 14h. No perfil validado com pesos, gerar e ler. No básico, ler apenas o enunciado |
| 2–3 min | Selecionar Python | A função solicitada remove duplicatas preservando a ordem. Tratar qualquer resposta como texto, sem executar. No básico, voltar ao caso manual |
| 3–4 min | Abrir o replay manual e inspecionar as quatro posições | [0,1], [1,2], [2,1], [3,0]. No passo 2, ambos já estão prontos. O passo 3 requer duas cargas |
| 4–5 min | Comparar LRU com B=2 e B=4 e abrir o custo | 3 versus 4 acertos de 8 e 5 versus 4 cargas. São contagens lógicas. Encerrar com a limitação e exportar o relatório |

Para repetir a comparação sem pesos, na pasta do kit crie um arquivo b4.json com `{"schema_version":1,"source":"synthetic","policy":"lru","capacity":4,"expert_bytes":64}`. Execute `python launch.py "$base" replay --config b4.json` e `python launch.py "$base" compare ID_B2 ID_B4 --exploratory` substituindo os IDs pelas duas execuções. A comparação deve listar capacity como incompatível e causal como falso. A diferença de contagem é descritiva.

## Perfil com modelo

Com o kit CPU instalado e ativo, em terminal na pasta do kit, usar uma vez com rede autorizada `python launch.py "$base" model prepare --profile granite-cpu`. Em seguida, sem depender da rede

```sh
python launch.py "$base" model verify --profile granite-cpu
python launch.py "$base" doctor --json
python launch.py "$base" verify --profile cpu
python launch.py "$base" generate --profile granite-cpu --policy native --example email-pt
python launch.py "$base" trace --profile granite-cpu --example python-pt
```

Se a verificação falhar ou faltar memória, permaneça no roteiro offline. Estes passos de inferência integral aguardam validação no equipamento alvo.

## Recuperação

- **RAM insuficiente**. Para o orçamento de referência CPU FP32 são estimados 6.731.022.336 bytes livres. Fechar aplicações, repetir doctor e usar a demonstração offline se a reserva for insuficiente.
- **CUDA ausente**. Conferir dispositivo, driver e distribuição PyTorch instalada. Repetir doctor e verify do perfil. CUDA exige comprovação independente.
- **Modelo incompleto**. Não misturar revisões. Conferir espaço, repetir prepare para retomar e confirmar todos os hashes com model verify.
- **Índice inválido**. Conferir versão do modelo, dimensão, origem e separação de treino. Isolar o índice incompatível e reconstruir no protocolo original. Não usar vizinhos do teste. Até validar, selecionar LRU.
- **Conexão perdida**. Verificar o terminal e a porta. Se a sessão expirar, fechar o processo com Ctrl+C, reiniciar e parear com o novo código. Consultar o histórico antes de reenviar.
- **Campanha pendente**. Cancelar pelo histórico, aguardar estado terminal e verificar os IDs. Usar o procedimento de [reversão](manutencao.md) se necessário.

## Vocabulário e limites

MoE é uma mistura de especialistas. A rota indica os especialistas escolhidos para uma posição. B é a capacidade de residência por camada. LRU expulsa o item usado há mais tempo. Um acerto significa que o especialista já estava disponível antes do pedido. TTFT mede o tempo até o primeiro token e RSS mede a memória física residente do processo. Seleção aproximada pode mudar a saída. O piloto E1 mede demandas de um traço distinto. Os controles novos usam dados sintéticos e não estabelecem benefício no Granite. Ver [caderno e auditoria](../pesquisa/caderno.md).
