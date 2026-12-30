# Dados locais e componentes

Use uma conta individual com diretório privado. A raiz é ROTALM_STATE ou ~/.rotalm. Os arquivos não são cifrados pela aplicação. Inclua no controle de acesso a paginação do SO, backups e histórico do terminal. Não use dados clínicos ou segredos.

| Informação | Destino e prazo | Remoção |
|---|---|---|
| Código de uso único e sessão | Terminal por até 5 min de validade, cookie HttpOnly Strict válido por uma hora e servidor em memória | Ctrl+C invalida ambos. Fechar o terminal e limpar dados do site 127.0.0.1 |
| Prompt e saída privados | Aba e fila em RAM. Últimos 128 fragmentos de até 16 execuções expiram na próxima consulta após 300 s do fim | Limpar no laboratório, fechar a aba e parar o servidor. Arquivos de entrada e redirecionamentos da CLI pertencem ao usuário |
| IDs, digest de pedido, configuração, métricas, rotas, eventos, avaliações públicas e votos | catalog.sqlite, WAL, pastas de ID e campaigns até remoção. Hashes podem permitir associação. Não usar texto pessoal como chave | `rotalm inventory`, `rotalm discard RUN KEY`, depois `--action trash --confirm "trash KEY"` e separadamente `--action purge --confirm "purge KEY"`. Restam metadados no catálogo |
| Logs de erro | errors.log mais três rotações de 256 KiB quando habilitadas | Encerrar o processo e apagar os arquivos selecionados |
| Snapshots e downloads | models e datasets por revisão, inclusive fragmentos interrompidos, sem prazo | Encerrar, conferir a revisão e remover a respectiva pasta |
| HTML, PDF, ZIP, auditorias, cópias e entradas de review-create | Caminho escolhido, sem expiração | Excluir individualmente. O ZIP de pesquisa pode identificar o ambiente por métricas. Conferir antes de compartilhar |

Para excluir uma pasta de estado inteira, primeiro parar CLI, navegador e serviço, conferir a raiz absoluta e guardar cópia se desejado. Só para um diretório dedicado escolhido explicitamente, usar `Remove-Item -LiteralPath 'C:\caminho\estado-escolhido' -Recurse -Confirm` ou `rm -ri -- /caminho/estado-escolhido`. Para arquivo individual omitir a recursão. Exclusão lógica e física não garantem apagamento forense.

## Fronteiras

O servidor aceita loopback IPv4 na origem exata, com cookie e cabeçalho extra para escrita. Evitar outros serviços não confiáveis no mesmo host. A interface carrega ativos locais, sem analytics, conexão a CDN ou armazenamento persistente de textos. A API usa no-store. Downloads públicos dependem de preparação explícita e revelam IP e recurso ao provedor. Instalação, consulta a registros e auditorias atualizadas também podem usar rede. O replay manual e o serviço instalado dispensam rede externa.

## Procedência e avisos

`python scripts/components.py .local/inventory` após npm ci gera components.json com hashes e origem dos dois locks, licenças declaradas quando observáveis e THIRD-PARTY.txt com textos originais de React, React DOM, scheduler, Lucide, Manrope e IBM Plex Mono. Manter avisos MIT, ISC e OFL e as condições de fontes e ícones nos ativos distribuídos. Pacotes Python conservam seus avisos em dist-info. Campo nulo ou vazio exige revisão na distribuição alvo antes de redistribuir dependências. Inventário inclui variantes opcionais e ferramentas fora da instalação básica.

Exemplos didáticos locais e dados sintéticos estão separados dos recursos externos. Granite IBM e traço E1 registrados como Apache-2.0 nos respectivos manifestos por revisão ficam fora do wheel. Conferir avisos originais em cada preparação. O projeto não recebeu licença de distribuição do titular.

## Verificação periódica

Rodar `npm --prefix web audit`, `pip-audit` nos ambientes isolados de cada perfil e `detect-secrets scan` nos arquivos rastreados. Manter resultados brutos fora do Git. Comparar com os registros atualizados antes de distribuição. Vite atualizado para 7.3.8, PyArrow para 23.0.1 e pytest para 9.0.3 após alertas dos registros. O alerta CVE-2026-137940 do Pillow 13.0.0 veio sem correção indicada. O relatório desenha a partir de dados locais, sem entrada de TIFF ou uso de ImageMath. Reavaliar ao mudar o renderizador. A consulta do ambiente básico e de desenvolvimento não cobre todos os extras de inferência.
