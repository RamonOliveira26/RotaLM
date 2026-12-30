# RotaLM | Caderno de reprodução

## Resumo para a banca

**Pergunta.** Com poucos especialistas residentes, o contexto consegue antecipar os próximos pesos a tempo de compensar o custo da decisão? Quanto se economiza ao executar um subconjunto escolhido após o roteador?

**Método.** Comparamos LRU, observação sem antecipação, busca contextual por índice e varredura. Em outro desenho comparamos roteamento integral, identidade por massa, limiar fixo e seleção adaptativa. O plano [técnico](../../examples/studies/technical.json) separa inicialização fria, cache ocupado, trajetória livre e prefixo fixo. Executamos 96 medições com duas entradas públicas, sem perdas. A unidade independente é a família, com um caso de desenvolvimento por família e três repetições técnicas. Os dois casos não permitem uma conclusão populacional.

**Resultado.** A antecipação aumentou o tempo até o primeiro token nos quatro estratos. Só a decisão já custou em média 2,96 ms no e-mail frio, para 16 decisões. O índice teve menor tempo de consulta acumulado em um dos quatro estratos. A seleção por massa reduziu as multiplicações de especialistas à metade. O custo por token subiu no e-mail e caiu menos de 5% em Python. A identidade com limiar um preservou as saídas. Com limiar 0,5 ambas mudaram. O controle não produz linguagem para aferir a perda de qualidade.

**Decisão.** Manter LRU e execução integral como referência. O ensaio documenta custos em RAM de uma miniatura NumPy FP64. Não valida desempenho do Granite, economia de energia ou utilidade linguística. A evidência disponível permite demonstrar o mecanismo e testar reprodutibilidade.

## Caderno operacional

1. Consulte os [requisitos e comandos](../../README.md), o [protocolo](protocolo.md) e o [piloto](piloto.md). Use Python 3.12 e o lock incluído. A campanha original foi obtida em Windows com Python 3.12.4. Os arquivos publicados são observações sintéticas sem respostas pessoais.
2. Copie apenas [o auditor](../../scripts/recalculate.py), [H1 e H3](h1-h3.json) e [H2](h2.json) para uma pasta vazia. Nela execute `python -I -S recalculate.py . quadro.json`. O auditor recalcula médias, omissões, igualdade de trajetórias e domínio em custo com a biblioteca padrão. Interrompe se a soma, contagem ou uma linha divergir. Refaça em outro destino para preservar resultados.
3. Para repetir as medições, use os comandos da [série exata](exata.md) e de [seleção](selecao-tecnica.md). O plano técnico foi registrado em 3e89cc6, o ensaio exato em b03ba0c e o de seleção em 9ab2e97. O processo por série registra saída não nula e não repõe amostras. Os tempos variam. Compare as identidades, os orçamentos e a completude antes do desempenho.
4. Para o alvo, faça a [preparação](../arquitetura/nativo.md) e a prévia de live-pilot.json. Verifique tokens, rotas, tolerância dos logits e custo de memória antes da intervenção. Registre novo piloto de desenvolvimento e congele um plano científico separado. Não recicle a partição técnica.

## Ficha de dados e de modelo

- O [banco de português](tarefas.md) contém 120 tarefas em 60 famílias. O sorteio histórico não garante isolamento de exemplos já vistos. Exclua famílias expostas com eligible e revise as paráfrases. A divisão antiga foi preservada para auditoria. Nenhuma nota de teste compõe o ensaio.
- E1 é um [registro externo do Sage](e1.md). A [recontagem](conferencia.md) usa 6.062.080 demandas, 3.813.136 acertos LRU em B=32 e 2.248.944 cargas. A pré-carga teve 2.317.220 cargas. As 68.276 adicionais constituem um resultado negativo de replay. Não misture esse índice com os pesos do Granite.
- O alvo [IBM Granite 3.0 1B A400M Instruct](https://huggingface.co/ibm-granite/granite-3.0-1b-a400m-instruct/tree/ffec3c35bdfd97a06f0b4cd5fcc92cd9b1584445) tem 24 camadas e escolhe 8 de 32 especialistas. A adaptação usa Transformers 4.53.3. A miniatura GraniteMoe em CPU foi usada nos controles anteriores de paridade. A série atual usa outro controle, NumPy com duas camadas, quatro especialistas, dois ativos, semente 17 e matrizes em RAM.
- Veja as [referências bibliográficas e a adaptação publicada](relacionados.md), as [regras de decisão](decisao.md) e as [ameaças à análise estatística](estatistica.md). Os relatórios individuais e de campanha têm [formatos de intercâmbio](../relatorios.md).

## Tabela para a monografia

| Hipótese | Comparação e exemplo manual | Resultado limitado ao controle | Pendente |
|---|---|---|---|
| H1 | E-mail frio, TTFT LRU de (418800 + 366000 + 678600) / 3 = 487800 ns | Contextual 1027333 ns. Em média 2962367 / 16 = 185148 ns por decisão, incluindo busca | Repetir com transferência física e perfil de latência do alvo |
| H2 | Python, prefixo de 8 tokens. 2 camadas × 2 especialistas × 8 = 32 pares, contra 16 por massa | TPOT médio 228,07 contra 219,14 µs, queda de 3,92%. Faltam notas e suporte estatístico | Margem de 2 pontos, rubrica cega e intervalo por família |
| H3 | E-mail frio, primeira repetição. 1964000 − 1849300 = 114700 ns adicionais no índice | A varredura teve menor tempo médio de busca em três estratos | Amortizar construção, confirmar fidelidade em escala e medir concorrência |

**Validade interna.** A ordem alternada não remove efeitos de escalonamento. A memória livre oscilou, não há isolamento de núcleo e o RSS é do processo. O aquecimento sintético preenche slots específicos. Inicialização do índice está fora do cronômetro. Baixa precisão amostral impede interpretar os pontos da fronteira de custo como vencedores.

**Validade externa.** Pesos residentes, cópia síncrona e ausência de atenção não representam SSD ou GPU. Dois exemplos de desenvolvimento não representam uma população de tarefas. Rótulos declarados e traces públicos não entram em confirmação. A bateria científica depende de RAM, calibração por revisão, validação de segurança numérica e avaliadores independentes.

**Estimativa revista.** O piloto NumPy levou cerca de 0,57 s de coleta. A última regressão do bloco de interface levou 316 s em Python e 3,6 min no navegador. Reserve pelo menos 15 minutos por tentativa de homologação offline nesta máquina e meia jornada para investigar incompatibilidades de instalação. Para o alvo reserve inicialmente a cota do piloto de oito execuções, até duas horas, e redimensione pela dispersão das diferenças. Não há base para estimar o tempo de GPU ou de revisão humana.

**Perguntas ao orientador.** Aceitar H3 como exploração separada? Há máquina com folga para 6,27 GiB livres e espaço para instrumentação? Como recrutar dois avaliadores e cobrir discordâncias? É necessária nova coleta de famílias para a precisão desejada?

## Roteiro de sete minutos

| Tempo | Demonstração |
|---|---|
| 0:00 a 0:50 | Apresentar o problema de memória e separar busca, residência e execução. |
| 0:50 a 1:50 | Abrir o controle manual e explicar por que três dos oito pedidos acertam. |
| 1:50 a 2:50 | Inspecionar as quatro posições e a troca de capacidade. |
| 2:50 a 3:50 | Comparar carregamentos com e sem cache e explicitar a origem sintética. |
| 3:50 a 4:50 | Mostrar o custo de decisão e o caso em que antecipar custou mais. |
| 4:50 a 5:50 | Apresentar os pares omitidos, as saídas diferentes e a falta de avaliação linguística. |
| 5:50 a 6:35 | Exportar, verificar o pacote e exibir a tabela recalculada. |
| 6:35 a 7:00 | Manter LRU como controle e expor as condições para confirmar no alvo. |
