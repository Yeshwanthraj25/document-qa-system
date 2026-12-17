$ErrorActionPreference = "Stop"

Set-Location -LiteralPath $PSScriptRoot
$projectRoot = Split-Path -Parent $PSScriptRoot

& uv run --project $projectRoot python (Join-Path $PSScriptRoot "run_job_alerts.py")
exit $LASTEXITCODE
