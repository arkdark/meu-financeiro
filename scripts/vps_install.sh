#!/usr/bin/env bash
set -euo pipefail

mkdir -p /home/ubuntu/meu-financeiro
tar -xzf /tmp/mf-deploy.tar.gz -C /home/ubuntu/meu-financeiro

cd /home/ubuntu/meu-financeiro/backend
if [ ! -d .venv ]; then python3 -m venv .venv; fi
. .venv/bin/activate
pip install --upgrade pip >/tmp/pip.log 2>&1
pip install -r requirements.txt >>/tmp/pip.log 2>&1
tail -3 /tmp/pip.log

set -a; . ./.env; set +a
export FLASK_APP=wsgi:app
flask db upgrade
flask seed-admin || true
echo APP_OK
