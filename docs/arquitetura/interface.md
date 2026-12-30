# Interface em português

Com Node 24 e o ambiente Python de desenvolvimento, execute `npm --prefix web ci --ignore-scripts`, `npm --prefix web run build` e `python -m rotalm serve --open`. Pareie com o código mostrado no terminal. Os ativos compilados são locais, incluindo Manrope e IBM Plex Mono. As páginas usam o fragmento da URL e recuperam navegação sem enviar dados da tela ao servidor.

Para testes, use `npm --prefix web test` com Chrome no Windows ou Chromium do Playwright no Linux. ROTALM_BROWSER permite escolher um canal instalado e ROTALM_PYTHON o interpretador. Os testes criam estado e pareamento temporários e não dependem dos pesos do operador. Os diagramas de abertura são ilustrações. Os resultados de simulação são identificados na tela.
