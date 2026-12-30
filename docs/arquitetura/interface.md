# Interface em português

Com Node 24 e o ambiente Python de desenvolvimento, execute `npm --prefix web ci --ignore-scripts`, `npm --prefix web run build` e `python -m rotalm serve --open`. Pareie com o código mostrado no terminal. Os ativos compilados são locais, incluindo Manrope e IBM Plex Mono. As páginas usam o fragmento da URL e recuperam navegação sem enviar dados da tela ao servidor.

Para testes, use `npm --prefix web test` com Chrome no Windows ou Chromium do Playwright no Linux. ROTALM_BROWSER permite escolher um canal instalado e ROTALM_PYTHON o interpretador. Os testes criam estado e pareamento temporários e não dependem dos pesos do operador. Os diagramas de abertura são ilustrações. Os resultados de simulação são identificados na tela.

## Primeira execução

Escolha Testar demonstração e confira 3 acertos em 8 pedidos. Em Recursos, importe examples/public/manual.jsonl com uma camada e quatro especialistas ou prepare o E1 para replay. A interface recebe um único pedido JSONL pequeno e preserva posições, camadas, especialistas e pesos. Para bases maiores use `rotalm import-trace ARQUIVO --layers 1 --experts 4` ajustando dimensões. Para o Granite registre uma pasta com a CLI ou confirme o preparo pela rede. Arquivos presentes ainda precisam de verificação. Interrompa um preparo por Cancelar. Em caso de falha confira o espaço e a origem e repita o preparo.
