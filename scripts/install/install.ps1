param([Parameter(Mandatory)][string]$Directory,[string]$ProfileName="offline")
$ErrorActionPreference="Stop"
$PythonPath = if ($env:ROTALM_PYTHON) { $env:ROTALM_PYTHON } else { "python" }
& $PythonPath -I "$PSScriptRoot/install.py" $Directory $ProfileName
exit $LASTEXITCODE
