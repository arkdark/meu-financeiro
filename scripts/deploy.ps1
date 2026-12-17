param(
  [string]$Server = "ubuntu@SEU_SERVIDOR",
  [string]$Key = "C:\caminho\para\sua-chave.key",
  [string]$RemoteDir = "/home/ubuntu/meu-financeiro"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "== Build frontend =="
Push-Location (Join-Path $root "frontend")
npm ci
npm run build
Pop-Location

Write-Host "== Package backend =="
$tmp = Join-Path $env:TEMP "meu-financeiro-deploy"
if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
New-Item -ItemType Directory -Force -Path $tmp | Out-Null

# backend (excluding venv/caches)
robocopy (Join-Path $root "backend") (Join-Path $tmp "backend") /MIR /XD .venv __pycache__ .pytest_cache /XF .env *.pyc | Out-Null
# frontend dist
New-Item -ItemType Directory -Force -Path (Join-Path $tmp "frontend") | Out-Null
Copy-Item -Recurse -Force (Join-Path $root "frontend\dist") (Join-Path $tmp "frontend\dist")
# scripts
Copy-Item -Recurse -Force (Join-Path $root "scripts") (Join-Path $tmp "scripts")

$archive = Join-Path $env:TEMP "meu-financeiro-deploy.tar.gz"
if (Test-Path $archive) { Remove-Item -Force $archive }
tar -C $tmp -czf $archive .

Write-Host "== Upload =="
ssh -i $Key -o StrictHostKeyChecking=no $Server "mkdir -p $RemoteDir"
scp -i $Key -o StrictHostKeyChecking=no $archive "${Server}:/tmp/meu-financeiro-deploy.tar.gz"

Write-Host "== Apply on server =="
$remote = @"
set -euo pipefail
mkdir -p $RemoteDir
tar -xzf /tmp/meu-financeiro-deploy.tar.gz -C $RemoteDir
cd $RemoteDir/backend
if [ ! -d .venv ]; then python3 -m venv .venv; fi
. .venv/bin/activate
pip install -r requirements.txt
export FLASK_APP=wsgi:app
# load env
set -a; [ -f .env ] && . .env; set +a
flask db upgrade
sudo systemctl restart meu-financeiro
sudo systemctl status meu-financeiro --no-pager -l | head -20
rm -f /tmp/meu-financeiro-deploy.tar.gz
echo DEPLOY_OK
"@

$remote = $remote -replace "`r`n", "`n"
ssh -i $Key -o StrictHostKeyChecking=no $Server "bash -s" << $remote

Write-Host "== Done =="
