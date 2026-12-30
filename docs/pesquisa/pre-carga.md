# Início do replay

Use windows(sample, 32, perfil, p) com perfil produzido por Profiles.fixed para task_diagnostic e o mesmo pedido excluído. Varie p entre 0, 4, 8, 16 e 32. Para cada camada os primeiros p entram em ordem inversa ao ranking. Assim o mais frequente permanece mais recente. O custo inicial é pago em todas as janelas, inclusive quando a entrada é expulsa sem uso.

As janelas de 8, 32 e 256 posições são cumulativas. Não some uma à outra. observed informa o comprimento real quando o pedido termina cedo. unused conta pré-cargas originais que ainda não atenderam uma demanda na janela, inclusive as já perdidas. Em E1, p=32 acrescenta 1.280 cargas por pedido. Compare loads, além de hits. O ensaio não mede duração de transferência.
