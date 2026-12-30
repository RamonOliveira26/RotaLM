# H1 e H3 no controle técnico

Use `python scripts/study_exact.py --output nova.json`. [Série original](h1-h3.json) com soma canônica d027faedf021de05f40ea0506467c0de2a40c19fd2efe5810f7a0ea6919cd189. O plano técnico identifica a configuração de todas as linhas. Os dez diagnósticos registraram os mesmos hashes de rotas e saídas por tarefa. Nas 48 medições sem trilha detalhada houve três repetições por condição, sem reposição ou processo perdido. A série separa cache vazio de cache previamente ocupado por 1 e 2 em cada camada. A alocação do índice ocorre fora do trecho medido. O orçamento de cópias nas condições paginadas é 6.144 bytes, além das matrizes de origem residentes em RAM.

| Caso e estado | TTFT LRU / observação / contextual (ms) | TPOT LRU / contextual (ms) | Busca índice / varredura (ms por execução) | Bytes copiados LRU / contextual | Desperdício contextual (B) |
|---|---|---|---|---|---|
| E-mail frio | 0,488 / 0,824 / 1,027 | 0,129 / 0,640 | 2,163 / 1,796 | 9216 / 39936 | 12288 |
| Python frio | 0,506 / 0,842 / 1,025 | 0,190 / 0,743 | 2,726 / 1,791 | 32256 / 39936 | 4608 |
| E-mail aquecido | 0,403 / 0,641 / 0,915 | 0,129 / 0,526 | 1,993 / 1,470 | 7680 / 38400 | 10752 |
| Python aquecido | 0,435 / 0,563 / 0,776 | 0,140 / 0,452 | 1,740 / 2,100 | 27648 / 36864 | 4608 |

O controle de decisão consulta sem copiar. A antecipação síncrona aumentou a latência nos quatro estratos. A varredura foi mais rápida em três deles, com o mesmo tráfego e apenas 32 perfis por camada. RSS amostrado de 48,8 a 48,9 MB, distinto do orçamento do cache. A adaptação global de Least-Stale empatou com LRU nas rotas nativas, com 0 acertos em B=2 e 26 e 13 em B=4 para e-mail e Python. Não generalize o resultado para inferência do Granite.

Em CPU com recursos, faça primeiro o diagnóstico com `rotalm bench run --config examples/studies/live-pilot.json`. Após verificar os pares rode `rotalm bench run --config examples/studies/live-timed.json` sem observador detalhado. As duas prévias são pilotos. A confirmação no alvo exige dimensionamento, nova validação de paridade e congelamento anterior ao teste.
