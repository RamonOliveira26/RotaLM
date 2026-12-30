param([string]$ProfileName = "dev")
$ErrorActionPreference = 'Stop'
$exe = if ($env:ROTALM_PYTHON) { $env:ROTALM_PYTHON } else { "python" }
& $exe (Join-Path $PSScriptRoot "bootstrap.py") $ProfileName
if ($LASTEXITCODE -ne 0) { throw "Falha ao preparar o perfil $ProfileName" }
