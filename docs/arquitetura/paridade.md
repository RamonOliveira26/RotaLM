# Comparação numérica

Com o perfil CPU rode `python -m rotalm.bench.parity` e use os argumentos opcionais email-pt ou python-pt para o modelo local. O código de saída 1 invalida a alegação de exatidão. Os arquivos NPZ temporários guardam apenas números dos exemplos públicos ou sintéticos.

Três processos novos sequenciais com uma thread, backend determinístico, atenção eager e cache KV. Em cada um executamos três decisões com prefixo imposto (reintrodução de IDs da própria entrada) e depois três decisões gulosas livres, com EOS desabilitado para igualar o horizonte. Medimos cada rota e coeficiente, último estado de cada camada e logits finais por passo. IDs e ordem precisam ser idênticos mesmo perto de empate. A regra CPU FP32 usa atol 1e-6 e rtol 1e-5. O erro relativo descritivo usa piso atol no denominador. Margens abaixo de duas tolerâncias absolutas sinalizam sensibilidade. Outros perfis precisam de calibração própria.
