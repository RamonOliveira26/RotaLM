# RotaLM

Experimento local de TCC sobre busca, residência e execução dos especialistas de um modelo de linguagem MoE. A pergunta é se o contexto disponível a tempo permite reduzir espera ou memória sem comprometer a resposta.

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
