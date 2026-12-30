# Ensaio local

Executar `python scripts/soak.py .local/short.json` para a matriz curta e adicionar `--cycles 128` para a janela longa. Cota de 8 a 512 alternâncias manuais com duas vagas, cancelamento e um excesso por ciclo. O cliente abandona a observação do buffer. Desconexão HTTP é coberta separadamente por Playwright no laboratório. Rodar sem otimização de asserts.

Após quatro ciclos medir máximos relativos e últimas duas amostras. Perfil offline admite mais 64 MiB de RSS, 24 descritores ou handles, quatro threads e 8 MiB de arquivos, sem crescimento de conexões ou filhos em repouso. Buffer limitado a 16 canais de 128 fragmentos. Amostrar após quatro operações. Spool inclui SQLite e resultados legítimos. Variação na cauda pede inspeção da série e repetição com janela maior. RSS isolado não identifica vazamento. Contagem de conexões se refere ao processo e as interrupções usam filhos exclusivos do ensaio. Não generalizar para inferência ou serviço mantido por dias.
