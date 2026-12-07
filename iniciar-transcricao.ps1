param(
    [ValidateSet('tiny', 'base', 'small')]
    [string]$Modelo = 'tiny',
    [int]$Porta = 8000
)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$pythonLocal = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonLocal)) {
    throw 'Ambiente virtual ausente. Prepare as dependencias antes de iniciar.'
}
$env:HF_HOME = Join-Path $PSScriptRoot '.cache\huggingface'
$env:TORCH_HOME = Join-Path $PSScriptRoot '.cache\torch'
$env:PYTHONUTF8 = '1'
$env:WLK_COMPUTE_TYPE = 'int8'
$env:WLK_BEAM_SIZE = '1'
New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot '.cache'), (Join-Path $PSScriptRoot 'transcricoes') | Out-Null
$eventos = Join-Path $PSScriptRoot ('transcricoes\sessao-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.jsonl')
Write-Host "Abra http://localhost:$Porta no navegador do notebook."
Write-Host "Permita o microfone e clique no botao de gravacao."
Write-Host "Transcricoes (eventos parciais e finais): $eventos"
$modeloArgs = @('--model', $Modelo)
$modeloLocal = Join-Path $PSScriptRoot ('.cache\models\faster-whisper-' + $Modelo)
if (Test-Path -LiteralPath (Join-Path $modeloLocal 'model.bin')) {
    $modeloArgs += @('--model_dir', $modeloLocal)
}
& $pythonLocal -m whisperlivekit.basic_server --host 127.0.0.1 --port $Porta @modeloArgs --language pt --backend faster-whisper --backend-policy localagreement --pcm-input --no-vac --min-chunk-size 2.0 --log-level INFO --event-log $eventos
exit $LASTEXITCODE
