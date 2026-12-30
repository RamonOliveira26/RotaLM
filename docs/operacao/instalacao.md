# Kit por usuário

CPython 3.12 x64 com venv e pip, Windows AMD64 ou Linux x86_64. Reserve pelo menos 1 GiB para o básico incluindo temporários e espaço adicional para campanhas e modelos. Só instalar de procedência verificada. Hashes locais conferem integridade, sem autenticar a origem.

Na máquina que prepara o kit, instalar o ambiente dev conforme README e compilar com `npm --prefix web ci --ignore-scripts` e `npm --prefix web run build`. Usar uv 0.8.22 no PATH ou definir UV com o executável. Preencher o cache do hatchling 1.27.0 por meio do bootstrap. Definir ROTALM_PYTHON com o caminho absoluto do Python 3.12 com pip. Usar o Python do ambiente dev na raiz para executar

```sh
python scripts/install/kit.py .local/kit --profile offline
```

A preparação consulta o registro de wheels binários. Para preparar sem rede use também `--cache PASTA` apontando para wheels de um kit anterior do mesmo sistema, arquitetura e perfil. Para conjuntos separados usar `--profile cpu` ou `--profile cuda` em nova pasta. Usam índices PyTorch CPU e cu128 respectivamente. Para CUDA é preciso confirmar compatibilidade do driver, dispositivo e caminho de inferência antes de declarar suporte. Esses kits opcionais não incluem pesos. Não distribuir o cache sem revisão de licenças.

Copie a pasta inteira para a máquina alvo equivalente e entre nela. No PowerShell com Python 3.12 no PATH

```powershell
./install.ps1 "$HOME/RotaLM" offline
python ./launch.py "$HOME/RotaLM" doctor --json
python ./launch.py "$HOME/RotaLM"
```

Em Bash

```bash
bash install.sh "$HOME/RotaLM" offline
python3.12 launch.py "$HOME/RotaLM" doctor --json
python3.12 launch.py "$HOME/RotaLM"
```

O instalador valida os arquivos do kit, cria o ambiente isolado em versions, testa ajuda, diagnóstico e demonstração em estado descartável e registra a primeira versão aprovada em current. Repetir a instalação revalida o ambiente existente. O iniciador usa uma porta livre de loopback e aceita comandos da CLI. A pasta data fica separada de versions. Digite o código do terminal somente na página local. Para parar use Ctrl+C e aguarde o encerramento do worker. Se outra aplicação ocupar a porta entre a escolha e a abertura, repita a inicialização. Node é necessário somente para compilar a interface.
