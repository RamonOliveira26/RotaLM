# Relatórios locais

Use `rotalm report ID --format pdf --output resultado.pdf`. O comando aceita IDs de execução, IDs de campanha do bench e o par `report ID_A --against ID_B`. O destino precisa ser novo. HTML autônomo, md e json compartilham os números do PDF. A opção compact substitui o nome do caso por agregado. A ordem das observações continua visível. Revise o arquivo antes de compartilhá-lo.

A é o controle. O delta de um par é B menos A. O ganho da campanha usa a convenção de economia do agregador. Gráficos só aparecem com medições disponíveis. Tempo em ns, bytes físicos separados de estimativas. O custo do simulador não estima geração. Uma repetição não sustenta inferência. A tabela equivalente e o espaço de revisão permitem registrar parecer separado do resultado congelado.

## Pacotes de evidências
Use `rotalm export ID --output ensaio.zip` e `.venv/Scripts/rotalm verify-bundle ensaio.zip` no Windows ou `rotalm verify-bundle ensaio.zip` com o ambiente ativo. Para um par acrescente `--against ID_B`. Use `--compact` para ocultar nomes dos exemplos. Arquive a soma do ZIP por canal confiável para conferir autoria separadamente. O verificador de integridade lê nove nomes fixos sem extrair, com limite de 16 MiB e entradas sem compressão. O programa instalado identifica a versão do exportador. Campos de revisão ausentes indicam pacote sem Git. A tabela CSV neutraliza fórmulas. Use os JSON para refazer as contas. A regeneração de modelos requer pesos e configuração originais.
