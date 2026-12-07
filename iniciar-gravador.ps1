param([int]$Porta = 8001)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = '1'
$env:HF_HOME = Join-Path $PSScriptRoot '.cache\huggingface'
$pythonLocal = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
Write-Host "Abra http://localhost:$Porta para gravar e transcrever depois."
Write-Host "Os arquivos ficam em $PSScriptRoot\gravacoes"
& $pythonLocal local_recorder.py --port $Porta
exit $LASTEXITCODE
