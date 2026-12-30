# Despacho seletivo em CPU

Use SparsePaged com Settings experimental, Gate da revisão correspondente e um controle de residência que corresponda à política configurada. Exija dispatch e selection no GenerationRequest. Cada tentativa usa uma instância nova, inclusive para recuperar a resposta integral. O fluxo padrão continua em Paged, sem intervenção.

O adaptador inverte a permutação nativa para decidir por token. Atualiza os pesos mantidos e filtra a sequência já agrupada antes da consulta ao pool. A multiplicação recebe somente os pares mantidos. Uma escolha integral passa os tensores originais ao kernel. O histórico contextual observa o top-K nativo da própria passagem, inclusive após um grupo reduzido.

Após o ensaio consulte dispatch.counters(). requested e executed contam pares. calls conta grupos multiplicados e blocks conta chaves distintas lidas, inclusive pré-carga. wasted_bytes reflete os bytes especulativos sem consumo até o instante da consulta. selection_ns mede a regra e rebuild_ns a preparação dos grupos. A intervenção é diagnóstica e ainda não habilita uso de produção.
