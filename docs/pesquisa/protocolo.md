# Protocolo congelado

Execute `python -m rotalm bench plan --config examples/pareado.json`. A prévia em JSON informa hash do plano, pares, ordens, hipóteses, limites e impedimentos locais. Não carrega os enunciados. As estimativas de tempo e disco são nulas sem custo prévio por unidade. O arquivo simples usa piloto e dois casos públicos. Para personalizar passe um objeto Study com settings aninhado e campos de estudo no nível superior.

Cada par combina família, caso, repetição e estado do cache. A é LRU integral. B segue settings. A ordem alterna pela paridade do índice do caso, repetição e semente. A prévia considera as duas unidades por par. As duas passagens de aquecimento do estado warm não contam como observações. Informe custos históricos que incluam sua preparação.

Piloto, validação e confirmação têm conjuntos de famílias independentes. Declare training, validation e reserved pelos IDs de família. Fixe índices, perfis, exclusões e recursos antes do início. O executor deve chamar freeze no diretório da campanha. O mesmo plano é idempotente e qualquer alteração exige novo estudo. Simulação só permite diagnóstico. Uma prévia sem impedimentos não substitui a verificação de integridade do modelo no trabalhador.
