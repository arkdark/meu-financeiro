# Meu Financeiro

App web mobile-first para controle financeiro da casa (família), com dashboard individual/geral, contas caixa e movimentações.

## Stack
- **Frontend:** React + Vite + TypeScript + Tailwind CSS
- **Backend:** Flask + SQLAlchemy + Flask-Login + Flask-Migrate
- **Banco:** SQLite no desenvolvimento local; PostgreSQL em produção

## Estrutura
- `backend/` — API Flask (`/api/*`)
- `frontend/` — SPA React
- `scripts/` — deploy e backup

## Rodar localmente (desenvolvimento)

### 1) Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# edite .env (SECRET_KEY, ADMIN_PASSWORD etc.)
$env:FLASK_APP="wsgi:app"
flask db upgrade  # após gerar migrations (ou use o banco SQLite direto no primeiro run)
flask seed-admin
python -m flask --app wsgi:app run --debug --port 5000
```

> No primeiro uso sem migrations, você pode gerar: `flask db init`, `flask db migrate -m "init"`, `flask db upgrade`.

### 2) Frontend
```powershell
cd frontend
npm install
npm run dev
```
O Vite faz proxy de `/api` para `http://127.0.0.1:5000`.

## Testes (backend)
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

## Docker (instalação rápida)

Pré-requisitos: Docker e Docker Compose.

```bash
cp .env.docker.example .env
# edite .env (senhas/chaves e porta se quiser)
docker compose up -d --build
```

Acesse em `http://localhost:8080` (ou `APP_PORT` definido no `.env`).

- `web` (Nginx) serve o frontend buildado e faz proxy de `/api/` para o backend.
- `backend` (Gunicorn/Flask) roda `flask db upgrade` e cria o admin inicial (`ADMIN_USERNAME`/`ADMIN_PASSWORD`) no start.
- `db` é um PostgreSQL 16 com dados persistidos no volume `pgdata`.
- Para logs: `docker compose logs -f backend`; para parar: `docker compose down` (use `-v` para apagar os dados do banco).

## Deploy (VPS Ubuntu + Nginx + Gunicorn + Cloudflare Tunnel)
Ver `PLANO.md` para o passo a passo completo. Resumo:
- Código em `/home/ubuntu/meu-financeiro` (backend + `frontend/dist`).
- Serviço systemd `meu-financeiro` rodando Gunicorn em `127.0.0.1:8000`.
- Nginx em `127.0.0.1:8080` servindo `frontend/dist` e proxy `/api/`.
- Cloudflare Tunnel apontando o hostname para `http://127.0.0.1:8080`.
- Backup diário via `scripts/backup.sh` (pg_dump + retenção 30 dias).

## Variáveis de ambiente (backend)
Veja `backend/.env.example`. Em produção: `SECRET_KEY`, `DATABASE_URL` (PostgreSQL), `SESSION_COOKIE_SECURE=true`, `ADMIN_*` para seed inicial.
