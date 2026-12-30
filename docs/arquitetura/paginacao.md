# Granite paginado

Crie Paged com diretório de origem, Pack validado e Pool exclusivo. Use miniature=True para o checkpoint salvo por tiny_granite. Não abra a referência nativa no mesmo processo. O adaptador aloca o esqueleto no dispositivo meta, descarta as duas projeções sem dados e instala apenas os parâmetros comuns lidos por chave, em CPU FP32. As tabelas rotativas são recriadas pela classe original e os pesos de entrada e saída religados antes de inferir.

O roteador original fornece contagens e pares agrupados ao despachante. O restante do forward, inclusive atenção, KV e escalas, é o da biblioteca. inventory relata os parâmetros e buffers vivos, deduplicando pesos vinculados e recusando views de armazenamento maior. Os bytes do pool são registrados separadamente por usage. Use close mesmo após falha.
