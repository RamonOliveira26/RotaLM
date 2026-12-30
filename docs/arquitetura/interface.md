# Interface em português

Com Node 24 e o ambiente Python de desenvolvimento, execute `npm --prefix web ci --ignore-scripts`, `npm --prefix web run build` e `python -m rotalm serve --open`. Pareie com o código mostrado no terminal. Os ativos compilados são locais, incluindo Manrope e IBM Plex Mono. As páginas usam o fragmento da URL e recuperam navegação sem enviar dados da tela ao servidor.

Para testes, use `npm --prefix web test` com Chrome no Windows ou Chromium do Playwright no Linux. ROTALM_BROWSER permite escolher um canal instalado e ROTALM_PYTHON o interpretador. Os testes criam estado e pareamento temporários e não dependem dos pesos do operador. Os diagramas de abertura são ilustrações. Os resultados de simulação são identificados na tela.

## Primeira execução

Escolha Testar demonstração e confira 3 acertos em 8 pedidos. Em Recursos, importe examples/public/manual.jsonl com uma camada e quatro especialistas ou prepare o E1 para replay. A interface recebe um único pedido JSONL pequeno e preserva posições, camadas, especialistas e pesos. Para bases maiores use `rotalm import-trace ARQUIVO --layers 1 --experts 4` ajustando dimensões. Para o Granite registre uma pasta com a CLI ou confirme o preparo pela rede. Arquivos presentes ainda precisam de verificação. Interrompa um preparo por Cancelar. Em caso de falha confira o espaço e a origem e repita o preparo.

## Laboratório

Selecione Granite com o perfil CPU disponível e use E-mail ou Python. Conte tokens antes de gerar para conferir o limite de 512 com a saída reservada. A miniatura usa quatro IDs fixos. Para comparar residência, escolha LRU ou Contextual e mantenha as mesmas vagas. Ambas preparam calibração antes de carregar o motor paginado. O tempo do motor inclui esse preparo e exclui fila. O contador de leituras registra bytes lógicos do armazenamento. A seleção por massa só está disponível na miniatura após consentimento por execução e pode mudar a resposta.

A aba pode guardar voluntariamente entrada e resposta no sessionStorage do navegador. Limpar apaga a cópia da execução em exibição. Por padrão a API guarda só metadados, rotas e IDs de exemplos públicos. A transmissão pode recuperar fragmentos até o limite do buffer. Uma tentativa por ID com entrada particular requer a cópia local. Nunca interprete a saída como HTML ou código.

## Rotas

Abra Inspecionar rotas ao concluir um trabalho. A página exibe até 96 registros e virtualiza as camadas. A janela agrupa posições na página e o clique avança entre registros do grupo. O total filtrado inclui todas as páginas. Um mesmo ID de transferência conta uma vez. Troque a camada, a fase ou o tipo de evento para restringir a consulta. Uma contagem ausente não equivale a zero. O número do pedido é ordinal e o inspetor não devolve texto.

## Comparações

Selecione duas execuções ou execute um novo par em sequência. A primeira condição usa LRU. A simulação permite trocar a política de residência. A miniatura e os exemplos públicos usam antecipação contextual no tratamento. Para rever respostas, habilite a retenção na aba antes de gerar no laboratório. Custos ausentes ficam sem valor. O pico do processo é o máximo de memória residente informado no Windows. O tempo simultâneo de leitura e cálculo faz parte da duração observada.

Use Inverter para trocar a referência do percentual. Um par avulso é descritivo. Para campanhas concluídas a estimativa por família e o intervalo, quando calculável, vêm da auditoria pareada. Mantenha separados os estratos frio e aquecido.

## Experimentos

Escolha a origem e uma ou duas famílias públicas. A janela usa antecipação de um passo, com duas condições sequenciais e cache frio ou aquecido. Para mudar essa dimensão do estudo use controles de pesquisa fora do piloto. Os limites são validados pelo servidor. Confirme somente depois de conferir a grade e o hash. As estimativas opcionais multiplicam os valores informados pelo número de execuções.

A fila mostra a quantidade à frente no instante consultado. Cada par exige A e B válidos. Duplicar copia a configuração para uma nova prévia e desmarca a seleção experimental. Cancelar preserva os pares já registrados. O conjunto reservado não é uma opção do piloto.

## Histórico e retenção
Use Histórico ou `rotalm inventory`. Filtre em UTC. A referência destaca valores diferentes. O inventário expõe parâmetros permitidos e tamanhos de artefatos. Pesos, dados compartilhados e diretórios de campanhas ficam fora do descarte. `rotalm discard RUN ID` mostra dependências. Para mover use `--action trash --confirm "trash ID"`. Restaure com restore ou apague com purge, repetindo verbo e ID. A lixeira lógica mantém bytes na cota e impede leitura. Backups novos excluem seu conteúdo. A limpeza remove somente o arquivo escolhido, preservando o registro da tentativa. Cópias antigas exigem cuidado separado.
No laboratório entrada, resposta e log opcional de estados duram até recarregar ou expirar a sessão. O navegador não recebe instrução de persistir texto. Rotas detalhadas são opcionais em disco. O catálogo mantém transições mínimas de auditoria. Rotas podem revelar padrões da entrada.

## Homologar localmente
Rode `npm --prefix web run build` e `npm --prefix web test`. A aplicação usa o dist empacotado em loopback e uma base descartável por teste. O percurso integrado bloqueia requisições externas, testa links diretos, teclado, largura, contraste e campanha com worker. Para habilitar os exemplos públicos defina ROTALM_PYTHON com Python CPU e ROTALM_WEB_GRANITE com a pasta da revisão verificada. Reserve espaço para uma cópia temporária. A variante com seleção exige validação numérica anterior e disponibilidade no laboratório. O teste registra o bloqueio quando o controle está desabilitado. Não habilite rede externa para a geração.
