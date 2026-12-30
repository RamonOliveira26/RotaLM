# H2 técnica · efeitos por exemplo de desenvolvimento

Use `python scripts/study_selection.py --output nova.json`. A [série de 48 medições](h2.json) separa oito tokens sob prefixos fixos das saídas livres. Três repetições técnicas por condição. A ordem é invertida na segunda. O classificador recebe só o texto. A condição adaptativa usa massa 0,5 com recuo por entropia, distância ou contexto desconhecido.

| Tarefa | Condição | Pares por prefixo | Omitidos por prefixo | TPOT médio (µs) | Bytes copiados | RSS (MB) | Saídas livres iguais / 3 | Dominado em custo |
|---|---|---|---|---|---|---|---|---|
| E-mail | LRU | 32 | 0 | 215,48 | 33792 | 48,04 | 3 | não |
| E-mail | τ=1 | 32 | 0 | 284,88 | 33792 | 48,07 | 3 | sim |
| E-mail | Massa | 16 | 16 | 261,07 | 13824 | 48,09 | 0 | não |
| E-mail | Adaptativa | 25 | 7 | 369,77 | 26112 | 48,09 | 3 | sim |
| Python | LRU | 32 | 0 | 228,07 | 33792 | 48,30 | 3 | sim |
| Python | τ=1 | 32 | 0 | 303,31 | 33792 | 48,30 | 3 | sim |
| Python | Massa | 16 | 16 | 219,14 | 16896 | 48,30 | 0 | não |
| Python | Adaptativa | 26 | 6 | 327,87 | 30720 | 48,30 | 0 | sim |

Domínio considera apenas pares executados e TPOT. Cada par omitido evita as projeções de subida e descida desse especialista. Os tokens gerados livremente divergiram mais no exemplo de Python sob adaptação. Igualdade de IDs não pontua linguagem. **Qualidade indisponível em todas as linhas**. A fronteira conjunta de latência e qualidade, a margem de 2 pontos e a eficácia estatística continuam pendentes. A redução de tempo de massa em Python não atingiu os 5% predefinidos. Não promover nenhum tratamento.

## Separação dos dados e revalidação

A família mixed-00 contém o exemplo público de Python. O sorteio histórico com semente 17 o colocava na partição de teste. Os exemplos públicos foram exercitados desde o desenvolvimento. Por isso o rótulo antigo não assegura independência. Mantenha os hashes históricos e use `rotalm.data.tasks.eligible` para excluir as famílias de demonstração e de testes unitários antes de definir nova confirmação. Nenhum texto ou escore reservado foi usado para ajustar índices. Não classificar essas observações como teste reservado.

Após obter memória, paridade e tabela de calibração do próprio Granite, use `python scripts/selection_live.py --experimental --table TABELA --digest SOMA --output NOVO` no perfil CPU. O piloto público fixa o prefixo na medição, separa a geração livre com EOS e registra rubrica automática por ID. Exige revisão humana e revalidação antes da confirmação. Um resultado curto ou inválido não substitui a série de prefixos.
