# RotaLM 0.1.0rc1 · parecer de lançamento local

Candidata acadêmica para uma pessoa, uma máquina e loopback IPv4. Uso aprovado para a demonstração manual no Windows x64 com CPython 3.12.4, condicionado à verificação da mesma revisão após o commit. A distribuição fica local, sem release nem tag pública. A [instalação](instalacao.md) inclui a interface, catálogo, exemplos públicos, seis avisos e dependências do perfil offline. Os dados e os pesos ficam separados.

| Capacidade C9 | Decisão | Fundamento |
|---|---|---|
| demo_ready | pass no Windows testado | Instalação fora da árvore, replay, pareamento, campanha curta, comparação, exportação verificada e restauração |
| cpu_ready | blocked_external | Miniatura validada. Faltam geração, paridade completa, despacho exato e relatório com Granite real |
| cuda_ready | blocked_external | Sem homologação de driver, dispositivo, transporte e equivalência na GPU |
| research_ready | blocked_external | Controles recalculados. Faltam campanha em modelo real, qualidade, revisão humana e auditoria dos respectivos resultados |
| experimental_selection | limitada ao controle sintético com adesão | τ=1 e adesão verificados em controles. Manter desativada por padrão. Não promover ao alvo real |

Git Bash exerce scripts no Windows. Linux x86_64 ainda precisa de uma execução em máquina própria. A decisão não cobre serviços de rede, concorrência multiusuário, sistemas móveis ou execução de código gerado.

## Evidências por requisito

| Área | Implementação principal | Teste ou percurso | Evidência |
|---|---|---|---|
| R01 | src/rotalm/core/hardware.py | tests/test_doctor.py | [008](../execucao/008.md) |
| R02 | src/rotalm/model | tests/test_native.py | [016](../execucao/016.md) |
| R03 | src/rotalm/replay | tests/test_replay.py e tests/test_e1.py | [024](../execucao/024.md) |
| R04 | src/rotalm/policy/search_index.py | tests/test_index.py e tests/test_predict.py | [032](../execucao/032.md) |
| R05 | src/rotalm/runtime/weight_store.py | tests/test_pool.py e tests/test_parity.py | [040](../execucao/040.md) |
| R06 | src/rotalm/runtime/prefetch_cpu.py | scripts/accept_exact.py | [048](../execucao/048.md) |
| R07 | src/rotalm/policy/mass.py | tests/test_selection.py | [056](../execucao/056.md) |
| R08 | src/rotalm/bench | tests/test_accept_bench.py | [064](../execucao/064.md) |
| R09 | src/rotalm/api | tests/test_runs.py e tests/test_queue.py | [072](../execucao/072.md) |
| R10 | web/src | web/tests/e2e/journey.spec.ts | [080](../execucao/080.md) |
| R11 | src/rotalm/reports e scripts/recalculate.py | tests/test_recalculate.py | [088](../execucao/088.md) |
| R12 | scripts/install e scripts/maintenance | scripts/release_check.py e scripts/accept_release.py | [095](../execucao/095.md) |

## O que se pode concluir

A referência manual com B=2 responde a 3 de 8 demandas sem nova carga. Em E1, das 6.062.080 demandas o LRU frio com B=32 atendeu 3.813.136 e exigiu 2.248.944 cargas. A inicialização histórica aumentou o custo total em 68.276 cargas. Esse traço não mede a latência do Granite.

Nos controles sintéticos novos, a busca contextual perdeu nas quatro condições medidas. Em seleção com τ=0,5, 16 de 32 pares foram omitidos e ambas as saídas mudaram. Preservar o controle LRU e execução integral. Nenhuma dessas medições comprova ganho de latência, energia, memória total ou qualidade no modelo completo. Ver [caderno](../pesquisa/caderno.md) e [revalidação](homologacao.md).

## Operação e verificação da revisão

Seguir o [início rápido](../../README.md), o [roteiro da banca](banca.md) e a [manutenção](manutencao.md). Antes de trocar o ambiente, criar cópia em pasta nova. Restaurar a versão apontada no backup com rollback. O estado anterior é preservado. Consultar os limites de [privacidade e dependências](privacidade.md).

A partir de uma árvore limpa, compilar a interface e o kit conforme [matriz](matriz.md). Guardar sob a pasta local de lançamento o kit em kit, a matriz em verification e a jornada em acceptance.json. Executar `python scripts/finalize.py --final PASTA`. Os comprovantes são history.json com as 96 revisões, SHA256SUMS e final.json. Examinar falhas, omissões e sistema operacional antes de usar o pacote. Sem parecer final da mesma revisão, bloquear o uso da candidata. Os hashes verificam integridade relativa ao manifesto local.
