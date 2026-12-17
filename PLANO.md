# Meu Financeiro — Plano de Implementação

> Status: plano aprovado em 2026-12-16. No repositório local já foram feitos apenas `git init` e a criação de `backend/.venv` (ambiente local, não versionar). A implementação do backend/frontend ainda não começou.

## 1. Decisões fechadas

- **Casa única**: todos os usuários veem as mesmas movimentações; cada movimentação tem um **responsável** (`user_id`). "Individual" filtra pelo usuário logado; "Geral" agrega todos.
- **Mês de referência**: `due_date` (vencimento) define a competência. `movement_date` é a data do registro/ocorrência.
- **Barras por conta caixa**: **Pago** (realizado) x **Em aberto** (não realizado) no mês; com ativação opcional de comparação com o mês anterior.
- **Ranking horizontal**: duas colunas — **Pago** e **Em aberto**, ordenação decrescente por valor, contas de despesa.
- **Conta caixa fixa/variável**: apenas classificação (sem recorrência automática).
- **Dashboard personalizável**: ocultar/exibir e arrastar para reordenar widgets; preferência salva por usuário (`preferences` JSONB).
- **Acesso**: domínio via **Cloudflare Tunnel** (TLS no Cloudflare); Nginx local + Gunicorn.
- **Backup**: cron diário no VPS com `pg_dump` para pasta local no VPS, retenção 30 dias.
- **Código local**: repositório Git local do projeto.

### Premissas (confirmadas na aprovação do plano)

- Valores em BRL (`R$`), interface pt-BR, mobile-first.
- **Saldo atual da carteira** = receitas realizadas − despesas pagas do mês selecionado (saldo realizado do mês).
- **Crédito total** = receitas realizadas do mês; abaixo, **a receber** = receitas em aberto do mês.
- **Despesas já pagas** = despesas realizadas do mês; abaixo, **falta pagar** = despesas em aberto do mês; ao lado, variação % do total previsto de despesas (pagas + em aberto) em relação ao mês anterior.
- **Saldo Geral** = mesmos cards/gráficos agregando todos os usuários.
- Usuários administradores fazem o CRUD de usuários; primeiro admin criado por comando CLI/seed.

## 2. Stack e estrutura

### Backend — Flask + PostgreSQL

Dependências: Flask 3, Flask-SQLAlchemy, Flask-Migrate (Alembic), Flask-Login, Werkzeug (hash de senha), psycopg[binary], gunicorn, pytest. Dev local pode usar SQLite por padrão; produção usa `DATABASE_URL` PostgreSQL.

```
meu-financeiro/
├── Meu Financeiro.md
├── PLANO.md
├── README.md
├── backend\
│   ├── requirements.txt
│   ├── wsgi.py
│   ├── .env.example
│   ├── app\
│   │   ├── __init__.py        # create_app, login manager, blueprints, CLI
│   │   ├── config.py
│   │   ├── extensions.py      # db, migrate, login_manager
│   │   ├── models.py          # User, CaixaAccount, Movement
│   │   ├── api\
│   │   │   ├── auth.py        # login, logout, me, trocar senha
│   │   │   ├── users.py       # CRUD usuários (admin)
│   │   │   ├── caixa_accounts.py
│   │   │   ├── movements.py
│   │   │   ├── dashboard.py
│   │   │   └── preferences.py
│   │   └── services\dashboard.py  # cálculo dos indicadores
│   ├── migrations\
│   └── tests\                 # pytest (auth, CRUDs, dashboard)
├── frontend\
│   ├── package.json
│   ├── vite.config.ts         # proxy /api no dev
│   ├── src\
│   │   ├── api\client.ts
│   │   ├── auth\AuthContext.tsx
│   │   ├── pages\ (Login, Dashboard, Movements, CaixaAccounts, Users)
│   │   ├── components\ (AppShell/BottomNav, cards, charts, layout editor, modals)
│   │   ├── lib\ (formatters BRL/datas, types)
│   │   └── styles\
└── scripts\
    ├── deploy.ps1             # build + upload + restart
    └── backup.sh              # copiado para o VPS (pg_dump + retenção)
```

### Frontend — React + Vite + TypeScript

Dependências: `react`, `react-dom`, `react-router-dom`, `recharts` (gráficos), `@dnd-kit/core` + `@dnd-kit/sortable` (reordenar), `lucide-react`, `@tanstack/react-query` (estado remoto), Tailwind CSS v4 (`@tailwindcss/vite`).

- Sessão por cookie `httpOnly` + `SameSite=Lax` (Flask-Login); em produção `Secure=True` (atrás do tunnel). Chamadas `fetch` com `credentials: 'include'`.
- Layout mobile-first: bottom nav (Dashboard, Movimentações, Contas, Usuários se admin), header com mês e logout. Breakpoints para tablet/desktop.

## 3. Modelo de dados

- **users**: `id`, `name`, `username` (unique), `password_hash`, `is_admin`, `active`, `preferences` (JSON), `created_at`.
  - `preferences` padrão: `{ "dashboard": { "individual": [...widgets ordenados com visible], "general": [...] } }`.
- **caixa_accounts**: `id`, `name` (unique), `kind` (`despesa` | `receita`), `expense_type` (`fixa` | `variavel`, obrigatório só quando `kind=despesa`, senão null), `color` (opcional para gráficos), `active`, `created_at`.
- **movements**: `id`, `caixa_account_id` (FK), `user_id` (FK responsável), `description`, `amount` (Numeric 12,2 > 0), `movement_date` (Date), `due_date` (Date), `is_realized` (bool), `realized_at` (DateTime nullable), `created_by_id`, `created_at`, `updated_at`.
  - Débito/crédito derivado de `caixa_account.kind` (despesa = débito, receita = crédito).

Regras: não excluir conta caixa com movimentações (409 — desativar); não excluir usuário com movimentações ou a si mesmo (409 — desativar); login rejeita usuário inativo.

## 4. API REST (`/api`)

- `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/change-password`
- `GET/POST /users`, `PUT/DELETE /users/<id>` — apenas admin
- `GET/POST /caixa-accounts`, `PUT/DELETE /caixa-accounts/<id>` — filtros `kind`, `active`
- `GET/POST /movements`, `PUT/DELETE /movements/<id>` — filtros `month=YYYY-MM`, `user_id`, `caixa_account_id`, `status=realizada|aberta`, `kind`, `q`, paginação; PATCH para alternar `is_realized` (define `realized_at`)
- `GET /dashboard?month=YYYY-MM` — retorna `individual` e `general`, cada um com `cards` e `expense_by_account` (paid, open, prev_paid, prev_open)
- `GET/PUT /me/preferences`

Erros em JSON `{error}` com status adequado (400 validação, 401 não autenticado, 403 sem permissão, 404, 409 conflito).

## 5. Dashboard — cálculo e widgets

Mês `M` (por `due_date`); escopo individual (`user_id` logado) ou geral (todos):

- `wallet_balance` = Σ receitas realizadas − Σ despesas realizadas
- `credit_received` = Σ receitas realizadas; `credit_to_receive` = Σ receitas em aberto
- `expenses_paid` = Σ despesas realizadas; `expenses_open` = Σ despesas em aberto
- `expense_change_pct` = (total previsto atual / total previsto mês anterior − 1) × 100
- `expense_by_account[]`: por conta caixa de despesa → `paid`, `open`, e do mês anterior `prev_paid`, `prev_open` (para comparação).

Widgets (IDs):

- `cards` — 3 cards (saldo, crédito, despesas) com valores secundários e variação %.
- `expense_bars` — gráfico de barras agrupadas por conta caixa: Pago x Em aberto; toggle "comparar mês anterior" exibe barras extras/claras do mês anterior.
- `expense_ranking` — duas colunas horizontais (Pago / Em aberto), ranking decrescente.
- Seções fixas: **Individual** e **Geral** (cada uma com os 3 widgets configuráveis). Modo "Editar layout": botões de olho (mostrar/ocultar) + drag handles; salvar via PUT preferences; layout padrão = todos visíveis na ordem acima.

## 6. Deploy no VPS (Ubuntu) + Cloudflare Tunnel

- **Pré-requisito do usuário**: token/credenciais do túnel Cloudflare e hostname do domínio (informar na implementação). Se o `cloudflared` já existir no VPS, reaproveitar; senão instalar e criar serviço systemd com a configuração do túnel apontando para `http://127.0.0.1:8080`.
- Preparação: instalar `python3-venv`, `postgresql`, `nginx` (e `cloudflared` se preciso); criar banco/role PostgreSQL `meu_financeiro` com senha gerada e salva em `/home/ubuntu/meu-financeiro/backend/.env` (`SECRET_KEY`, `DATABASE_URL`, `FLASK_APP`, `ADMIN_*`), permissão 600.
- Código em `/home/ubuntu/meu-financeiro` (backend + `frontend/dist` buildado localmente).
- **systemd** `meu-financeiro.service`: Gunicorn `-w 2 -b 127.0.0.1:8000 wsgi:app`, `User=ubuntu`, `Restart=always`, `EnvironmentFile`, enabled; executar `flask db upgrade` e criar admin inicial.
- **Nginx** em `127.0.0.1:8080`: serve `frontend/dist` com fallback `index.html`, proxy `/api/` para `127.0.0.1:8000`.
- **Backup**: `/home/ubuntu/scripts/backup.sh` (pg_dump formato custom → `/home/ubuntu/backups/meu-financeiro/meu-financeiro-<timestamp>.dump`, remove > 30 dias) + crontab diário 03:00; registrar log.
- **Deploy local** `scripts/deploy.ps1`: `npm run build` → empacota backend source + `frontend/dist` → scp/ssh → `pip install -r requirements.txt` → `flask db upgrade` → restart systemd. Cópia do código permanece no repositório Git local.

## 7. Etapas de implementação

1. Inicializar Git local e scaffold backend (config, extensions, models, migrations, CLI seed-admin).
2. Implementar auth + CRUD usuários + testes.
3. Implementar CRUD contas caixa + CRUD movimentações + testes.
4. Implementar serviço/endpoint do dashboard e preferences + testes.
5. Scaffold frontend (Vite, Tailwind, router, auth context, AppShell); páginas Login, Movimentações (lista/filtros/form), Contas Caixa, Usuários.
6. Dashboard: cards, gráfico de barras, ranking em duas colunas, seletor de mês, seções Individual/Geral, editor de layout com dnd/visibilidade salvo.
7. README e scripts de deploy/backup.
8. Provisionar VPS (Postgres, Gunicorn, Nginx, backup, systemd), publicar via túnel Cloudflare e validar em produção.

## 8. Verificação

- Backend: `pytest` (auth, permissões admin, validações, regras de exclusão, cálculos do dashboard com fixtures conhecidas incluindo mês anterior e escopos individual/geral).
- Frontend: `npm run build` + `tsc`; teste manual local via Vite com backend em SQLite (login, CRUDs, dashboard, reordenar/ocultar widgets e recarregar para confirmar persistência).
- Produção: `systemctl status meu-financeiro`, `curl` local via SSH no Nginx, acesso pelo domínio do túnel (login, criação de dados de teste), rodar backup manual e conferir arquivo + agendamento no cron.

## 9. Dados do VPS (genérico)

- VPS: informe o host/IP do seu servidor
- Usuário: `ubuntu` (ajuste conforme seu servidor)
- Acesso SSH: use sua chave local (nunca versionar chaves/credenciais no repositório)
- Acesso público: domínio via Cloudflare Tunnel (configure hostname/token no painel)
