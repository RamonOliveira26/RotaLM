# Desenho de ablação

Use o produto DESIGN de três políticas de residência (LRU, somente observação e contextual) e três políticas de execução (integral, massa com τ fixo e τ condicionado). A observação usa a residência LRU enquanto calcula a busca. Para cada par crie nove trabalhadores isolados. Chame measure_cell com uma instância nova de Paged ou SparsePaged, controle Contextual e pedido correspondente. As respostas não são entradas de outras células. Apenas o avaliador posterior deve compará-las.

Registre as condições inviáveis com status blocked_external e identifique o par. Não atribua custos observados a essas linhas. Uma célula ausente, duplicada, degradada ou com protocolo diferente impede o contraste. Preserve a configuração completa do índice e do modelo, o dispositivo, orçamento, precisão e a entrada. O custo do sinal textual é registrado em todos os braços. O tamanho do índice é o serializado, separado de RSS.

Para cada grandeza, diferenças positivas indicam aumento em relação ao controle especificado. Estime busca por observação menos LRU e movimentação por contextual menos observação, ambas integrais. Estime seleção por massa menos integral sob LRU e efeito do limiar por condicional menos massa sob LRU. A interação é a diferença combinada menos a soma dos efeitos isolados.

Na miniatura o indicador de qualidade numérica é a fidelidade à distribuição de referência do primeiro passo, medida por Jensen–Shannon. Zero é o ótimo. Uma divergência positiva significa perda de fidelidade mesmo se o ID guloso não mudar. A qualidade linguística e as notas por tarefa exigem o banco de avaliação e um modelo apto. O controle sintético de custos serve para verificar os sinais dos contrastes.
