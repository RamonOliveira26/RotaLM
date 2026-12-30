# Executar e retomar

Rode `python -m rotalm bench run --config examples/pareado.json`. A primeira linha mostra o ID da campanha. Repita com `--resume ID` para reconciliar o manifesto e executar apenas unidades sem resultado válido. As pastas privadas campaigns/ID incluem plano congelado, registros por tentativa com hash e checkpoint do último par. Use um único proprietário por campanha. A verificação de integridade precede a retomada. Falhas anteriores permanecem e invalidam conclusões automáticas.

Para um diagnóstico mais curto use esta configuração em arquivo local.

```json
{"settings":{"policy":"contextual","paired_with":"lru","repetitions":1,"seed":42},"cache":["cold"],"cases":["email-pt","python-pt"],"families":["email","python"]}
```

Um processo por unidade, lote um, semente compartilhada por par, limites de threads para PyTorch e BLAS, sem afinidade fixa. O executor aguarda a saída antes de iniciar o próximo. O limite de memória é amostrado e o de duração é verificado durante a espera. A preparação temporária do modelo exige espaço adicional ao teto de registros. O tratamento de cancelamento encerra a árvore do trabalhador.

Em simulação os IDs de caso selecionam duas sequências construídas. Eventos emitidos representam grupos lógicos. Pré-carga inicial simulada conta separadamente de cargas de demanda. Não interprete tempos de replay como inferência. O estado quente simulado executa dois grupos de aquecimento antes da medida.

Para inferência em CPU informe topologia, limite de memória, prazo e perfil de dependências compatíveis. O processo de preparação é separado do despachante. No estado frio a janela começa antes de abrir o motor paginado. No quente execute dois prefixos de aquecimento independentes, preserve o pool e reinicialize KV e histórico. O cache de páginas do SO continua livre. O perfil público desta versão usa calibração local de demonstração e τ fixo quando selecionado. O modo condicional exige tabela congelada e fica fora desse executor. A campanha confirmatória exige validação adicional de identidade e partições.
