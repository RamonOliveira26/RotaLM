# Reproduzir o ensaio offline

Na raiz com o ambiente de desenvolvimento, use uma pasta nova.

```sh
python scripts/accept_bench.py .local/aceite-bench
python scripts/accept_bench.py .local/aceite-bench/minimal --audit
python scripts/accept_bench.py .local/aceite-bench/detailed --audit
```

O relatório apresenta a diferença por par e braço no tempo total do serviço simulado, na ordem detalhado menos mínimo. A coleta mínima é a principal. O diagnóstico acrescenta a materialização das decisões em cada passo. Dois casos, uma repetição e cache frio servem para testar a integração. Não são amostra suficiente para eficácia. A análise deixa a hipótese pendente sem verificação externa.

Para uma campanha existente use --audit na pasta campaigns/ID sob o estado privado. Os arquivos attempt-ID.json registram par, braço, semente e sequência. Localize o par pelo ID e preserve ambos os braços. Para reproduzir, copie o objeto study do plano em configuração nova e rode bench run. A opção --resume é reservada a unidades incompletas. Nunca edite os registros originais.

Compare os hashes de componentes determinísticos e os indicadores recalculados de cada pasta. A tolerância operacional de tempo entre execuções deste diagnóstico é o timeout de 300 s por unidade. É um limite de funcionamento e não uma meta de regressão de desempenho. Alterar uma entrada sem atualizar sua identidade deve interromper o reprocessamento.
