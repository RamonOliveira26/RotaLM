# RotaLM

Experimento local de TCC sobre busca, residência e execução dos especialistas de um modelo de linguagem MoE. A pergunta é se o contexto disponível a tempo permite reduzir espera ou memória sem comprometer a resposta.

## Desenvolvimento

Use Python 3.12 e uma pasta dedicada. O [inventário](docs/arquitetura/inventario.md) delimita os recursos. Consulte as [evidências por etapa](docs/execucao/) para distinguir implementação, testes sintéticos e medições de hardware. Não há selo de desempenho. Seleção aproximada exige adesão explícita e pode alterar a saída.

## Dados

Uma máquina, um operador. Guarde pesos e estado fora do pacote. Use apenas entradas sintéticas ou públicas documentadas nos testes. Desative por padrão a retenção de texto pessoal. Não envie prompts para serviços externos nem execute código produzido pelo modelo. Revise o conteúdo de cada exportação e os arquivos preparados para commit. Exclusão de registros locais deve ser explícita e auditável. O Git recebe código, documentação e exemplos públicos revisados.
Consulte o [desenho experimental](docs/pesquisa/escopo.md) e a [matriz de aceite](docs/pesquisa/matriz.md).
