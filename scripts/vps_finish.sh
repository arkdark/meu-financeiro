#!/usr/bin/env bash
set -euo pipefail

cd /home/ubuntu/meu-financeiro/backend
if [ ! -d .venv ]; then python3 -m venv .venv; fi
. .venv/bin/activate
pip install --upgrade pip >/tmp/pip.log 2>&1
pip install -r requirements.txt >>/tmp/pip.log 2>&1
tail -2 /tmp/pip.log

set -a; . ./.env; set +a
export FLASK_APP=wsgi:app
flask db upgrade
flask seed-admin || true

sudo cp /tmp/meu-financeiro.service /etc/systemd/system/meu-financeiro.service
sudo systemctl daemon-reload
sudo systemctl enable --now meu-financeiro

sudo cp /tmp/nginx-meu-financeiro.conf /etc/nginx/sites-available/meu-financeiro
sudo ln -sf /etc/nginx/sites-available/meu-financeiro /etc/nginx/sites-enabled/meu-financeiro
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx

mkdir -p /home/ubuntu/backups/meu-financeiro /home/ubuntu/scripts
cp /home/ubuntu/meu-financeiro/scripts/backup.sh /home/ubuntu/scripts/backup.sh
sed -i 's/\r$//' /home/ubuntu/scripts/backup.sh
chmod +x /home/ubuntu/scripts/backup.sh
DB_PASS=$(grep '^DATABASE_URL=' /home/ubuntu/meu-financeiro/backend/.env | sed -E 's#.*://[^:]+:([^@]+)@.*#\1#')
printf '127.0.0.1:5432:meu_financeiro:meu_financeiro:%s\n' "$DB_PASS" > /home/ubuntu/.pgpass
chmod 600 /home/ubuntu/.pgpass
( crontab -l 2>/dev/null | grep -v backup.sh; echo '0 3 * * * /home/ubuntu/scripts/backup.sh >> /home/ubuntu/backups/meu-financeiro/backup.log 2>&1' ) | crontab -

echo SETUP_OK
