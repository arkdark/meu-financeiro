#!/usr/bin/env bash
set -euo pipefail

DB_PASS=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
ADMIN_PASS=$(python3 -c "import secrets; print(secrets.token_urlsafe(18))")

sudo -u postgres psql -v ON_ERROR_STOP=1 <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'meu_financeiro') THEN
    CREATE ROLE meu_financeiro LOGIN PASSWORD '${DB_PASS}';
  ELSE
    ALTER ROLE meu_financeiro WITH PASSWORD '${DB_PASS}';
  END IF;
END
\$\$;
SQL

sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='meu_financeiro'" | grep -q 1 || \
  sudo -u postgres createdb -O meu_financeiro meu_financeiro

sudo mkdir -p /home/ubuntu/meu-financeiro/backend
cat > /tmp/mf.env <<ENV
FLASK_APP=wsgi:app
FLASK_ENV=production
SECRET_KEY=${SECRET}
DATABASE_URL=postgresql+psycopg://meu_financeiro:${DB_PASS}@127.0.0.1:5432/meu_financeiro
SESSION_COOKIE_SECURE=true
ADMIN_NAME=Administrador
ADMIN_USERNAME=admin
ADMIN_PASSWORD=${ADMIN_PASS}
ENV
sudo mv /tmp/mf.env /home/ubuntu/meu-financeiro/backend/.env
sudo chown ubuntu:ubuntu /home/ubuntu/meu-financeiro/backend/.env
sudo chmod 600 /home/ubuntu/meu-financeiro/backend/.env
echo DB_OK
