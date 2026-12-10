# Resumen de la suite Python de ORION OS en una linea, para verificar sin que el
# escaping de cmd.exe destruya los filtros.
$ErrorActionPreference = 'Continue'
Set-Location 'C:\ORION OS'
$log = '.jarvis\pytest-summary.log'
python -m pytest -q --timeout=90 -p no:cacheprovider *> $log
$code = $LASTEXITCODE
Write-Output "EXIT=$code"
Write-Output "SIZE=$((Get-Item $log).Length)"
Get-Content $log |
    Where-Object { $_ -match '(?i)\bpassed\b|\bfailed\b|\berror\b|\bFAILED\b|\bERROR\b|short test summary' } |
    Select-Object -Last 25
