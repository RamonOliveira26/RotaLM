# Configuração v1

Use `from rotalm.config.schema import resolve` e `resolve(Path("examples/replay-mini.json")).canonical()` para obter o JSON efetivo sem campos livres. Precedência crescente de padrões, objeto JSON, ambiente (ROTALM_DEVICE, ROTALM_SEED e ROTALM_MAX_NEW_TOKENS), overrides tipados. O chamador informa os dispositivos detectados em devices. CPU é o padrão. Não há placeholders.

Capacidade conta especialistas por camada. Para orçamento global em bytes use capacity nulo e budget_bytes positivo. Capacidade menor que K exige execução em partes. A seleção exige policy selection e experimental verdadeiro. O exemplo Granite descreve a topologia esperada para conferência posterior com pesos locais.
