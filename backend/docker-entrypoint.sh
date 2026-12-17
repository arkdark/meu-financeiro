#!/bin/sh
set -e

export FLASK_APP="${FLASK_APP:-wsgi:app}"

echo "Aplicando migrações do banco..."
flask --app wsgi:app db upgrade

if [ -n "${ADMIN_PASSWORD:-}" ]; then
  echo "Garantindo usuário administrador inicial..."
  flask --app wsgi:app seed-admin || true
fi

echo "Iniciando Gunicorn..."
exec gunicorn -w "${GUNICORN_WORKERS:-2}" -b 0.0.0.0:8000 wsgi:app
