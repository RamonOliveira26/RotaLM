# RotaLM

Experimento local de TCC sobre busca, residência e execução dos especialistas de um modelo de linguagem MoE. A pergunta é se o contexto disponível a tempo permite reduzir espera ou memória sem comprometer a resposta.

## Demonstração rápida · 0.1.0rc1

Com CPython 3.12 x64, abra um terminal **na pasta do kit da sua plataforma**. Para gerar o kit a partir do código, consulte [instalação](docs/operacao/instalacao.md). Os exemplos locais dispensam rede e pesos. O terminal deve permanecer aberto enquanto o serviço estiver em uso.

### PowerShell

```powershell
$base = "$HOME/RotaLM"
./install.ps1 $base offline
python launch.py $base verify --profile offline
python launch.py $base doctor --json
python launch.py $base demo --offline
python launch.py $base replay --config examples/replay-mini.json
python launch.py $base bench plan --config examples/pareado.json
python launch.py $base bench run --config examples/pareado.json
python launch.py $base
```

### Bash

```bash
base="$HOME/RotaLM"
bash install.sh "$base" offline
python3.12 launch.py "$base" verify --profile offline
python3.12 launch.py "$base" doctor --json
python3.12 launch.py "$base" demo --offline
python3.12 launch.py "$base" replay --config examples/replay-mini.json
python3.12 launch.py "$base" bench plan --config examples/pareado.json
python3.12 launch.py "$base" bench run --config examples/pareado.json
python3.12 launch.py "$base"
```

No Windows com Git Bash, use o executável Python 3.12 disponível, por exemplo `python`, ou seu caminho absoluto em ROTALM_PYTHON. Abra o endereço 127.0.0.1 impresso, digite o código de uso único e use Ctrl+C para encerrar. A campanha do exemplo é uma simulação. Confira a tabela do replay antes de comparar estratégias.

**Resultado esperado** com B=2 e LRU, 3 de 8 demandas já atendidas, 5 cargas lógicas, estado final [3, 0]. No traço histórico E1 o total e o modelo são outros. Nas novas medições sintéticas a busca contextual ficou mais lenta nas quatro condições testadas. Conservar a referência LRU. A eficácia com pesos completos permanece em aberto.

Para abrir um resultado, substitua ID pela execução impressa em `python launch.py "$base" report ID --format html --output resultado.html`. Para localizar artefatos use `python launch.py "$base" inventory`. Revise o [guia de privacidade e limpeza](docs/operacao/privacidade.md) antes de descartá-los. Veja [atualização e restauração](docs/operacao/manutencao.md), [roteiro da banca e diagnóstico](docs/operacao/banca.md) e [matriz de testes](docs/operacao/matriz.md).

### English summary

RotaLM is a local academic tool for studying mixture-of-experts routing, cache residency and execution costs. Build a platform-specific offline kit, run the installer with CPython 3.12 x64 and try the manual replay above. Three hits out of eight are a correctness check. Real-model speed, output quality and GPU support still require independent validation. Keep model weights and private state outside the repository.

## Desenvolvimento

Use Python 3.12 e uma pasta dedicada. O [inventário](docs/arquitetura/inventario.md) delimita os recursos. Consulte as [evidências por etapa](docs/execucao/) para distinguir implementação, testes sintéticos e medições de hardware. Não há selo de desempenho. Seleção aproximada exige adesão explícita e pode alterar a saída.

## Dados

Uma máquina, um operador. Guarde pesos e estado fora do pacote. Use apenas entradas sintéticas ou públicas documentadas nos testes. Desative por padrão a retenção de texto pessoal. Não envie prompts para serviços externos nem execute código produzido pelo modelo. Revise o conteúdo de cada exportação e os arquivos preparados para commit. Exclusão de registros locais deve ser explícita e auditável. O Git recebe código, documentação e exemplos públicos revisados.
Consulte o [desenho experimental](docs/pesquisa/escopo.md) e a [matriz de aceite](docs/pesquisa/matriz.md).

## Instalação do código-fonte

Em Windows x64 use `./scripts/bootstrap.ps1 dev`. Em Linux x86-64 use `bash scripts/bootstrap.sh dev`. Se necessário defina ROTALM_PYTHON com o caminho completo do Python 3.12 com pip. A primeira execução requer rede. O bootstrap instala uv localmente e usa uv.lock com hashes do PyPI e índices explícitos do PyTorch CPU e cu128. Para repetir sem rede com o cache preenchido, defina UV_OFFLINE=1.

Ative o ambiente com `.venv\Scripts\Activate.ps1` ou `source .venv/bin/activate`. A partir da raiz use `python -m rotalm --help`, `rotalm --version` e `python -m pytest -q`. Para outros perfis substitua dev por basic, cpu ou cuda. Cada um usa .venv seguido de hífen e do nome do perfil. Execute cada sistema em checkout próprio.

## Verificação

Rode `python scripts/check.py quick` para formato, lint, tipos e testes offline ou `python scripts/check.py block` para incluir casos lentos. Use `python -m pytest -rs --with-model --with-cuda --with-ui --with-slow` com recursos adicionais disponíveis. CI manual pelo proprietário com resumo de estados retido por três dias.

Use `python -m rotalm doctor --json` para conferir o equipamento e consulte os [pressupostos da estimativa](docs/arquitetura/diagnostico.md).

O [guia de preparação](docs/arquitetura/preparacao.md) descreve a instalação opcional dos pesos e a validação offline. Para manter o estado no checkout privado use `$env:ROTALM_STATE="$PWD\.local\state"` no PowerShell ou `export ROTALM_STATE="$PWD/.local/state"` em Bash.

## Geração de referência

Use `./scripts/bootstrap.ps1 cpu` ou `bash scripts/bootstrap.sh cpu` e ative .venv-cpu. Para uma demonstração sem downloads de pesos use os dois primeiros comandos. O perfil mini gera apenas IDs sintéticos. Os demais comandos exigem a preparação do Granite e memória suficiente. Em máquinas com RAM limitada consulte doctor novamente antes de carregar o modelo.

```sh
python -m rotalm generate --profile mini --max-new-tokens 3
python -m rotalm trace --profile mini --max-new-tokens 3 --json
python -m rotalm generate --profile granite-cpu --policy native --example email-pt
python -m rotalm trace --profile granite-cpu --example python-pt --json
```

Para texto privado, use --stdin ou --file seguido do caminho de um arquivo UTF-8 em lugar de --example. A saída do terminal ou JSON inclui a resposta e pode ser sensível. Os artefatos persistidos contêm apenas metadados e, se trace foi solicitado, as rotas. Acesse o manifesto por `Catalog(state_root().parent).read(run_id, manifest)` com os IDs da saída JSON. Interrompa com Ctrl+C.

Consulte a [referência nativa](docs/arquitetura/nativo.md), a [captura](docs/arquitetura/captura.md) e os [exemplos](docs/arquitetura/entradas.md).

## Demonstração e reprodução

Em um perfil básico, sem rede e sem pesos, execute `python -m rotalm demo --offline`. A tabela mostra o estado anterior, os acertos e as expulsões. Guarde o ID impresso e substitua ID em `python -m rotalm inspect ID --json`. Com PyTorch instalado a demonstração executa também o controle sintético.

```sh
python -m rotalm replay --config examples/replay-mini.json
python -m rotalm import-trace examples/public/manual.jsonl --layers 1 --experts 4
python -m rotalm.data.e1 --prepare
python -m rotalm replay --config examples/replay-e1.json --check --json
```

A preparação E1 requer rede somente no primeiro download. Use o mesmo ROTALM_STATE em todas as chamadas. A conferência compara cada pedido com uma recontagem independente. Em divergência retorna 4 e identifica execução e artefato. Em sucesso files associa pedido a artefato, consultável por Catalog.read. Cada registro inclui janelas cumulativas, política fria e inicializada. Veja [procedência E1](docs/pesquisa/e1.md), [regras de contagem](docs/pesquisa/pre-carga.md) e [validação histórica](docs/pesquisa/conferencia.md). Os resultados são simulações. Não converta acertos em velocidade.

## Pesquisa

Consulte o [caderno do TCC](docs/pesquisa/caderno.md) para reproduzir as tabelas, entender o controle sintético e verificar quais hipóteses aguardam medição no alvo.
