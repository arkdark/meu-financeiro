from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from ..extensions import db
from ..models import CaixaAccount, Movement, User
from .dashboard import get_dashboard


SYSTEM_OVERVIEW: dict[str, Any] = {
    "app": "Meu Financeiro",
    "descricao": (
        "Aplicativo web mobile-first de controle financeiro de uma casa (família), com casa única "
        "(todos veem as mesmas movimentações) e responsável por movimentação. Interface em pt-BR, valores em BRL."
    ),
    "telas": {
        "Dashboard": (
            "Resumo por mês usando a data de vencimento (due_date). Seções Individual (só usuário logado) e Geral "
            "(todos). Cards: saldo da carteira (receitas realizadas - despesas pagas), crédito recebido/a receber "
            "(com barra e % recebido), despesas pagas/falta pagar (com barra, % pago e variação do total previsto vs "
            "mês anterior). Gráfico de barras pago x em aberto por conta caixa (com comparação do mês anterior) e "
            "ranking pago/em aberto. Layout personalizável por usuário (ocultar/reordenar widgets)."
        ),
        "Movimentações": (
            "CRUD de receitas/despesas por vencimento. Filtros por mês, busca, status (em aberto/realizadas) e tipo "
            "(despesas/receitas). O círculo ao lado da movimentação alterna realizada/paga x em aberto. Campos: "
            "descrição, conta caixa, valor, data do registro (movement_date), vencimento (due_date), responsável e "
            "checkbox 'já realizada/paga'."
        ),
        "Contas caixa": (
            "Categorias de receita ou despesa; despesas são classificadas como fixa ou variável. Podem ser ativadas/"
            "desativadas. Contas com movimentações não podem ser excluídas (desative)."
        ),
        "Relatórios": (
            "Relatório Extrato em PDF com filtros: período livre (De/Até), data considerada (Lançamento=movement_date, "
            "Pagamento=realized_at, Vencimento=due_date), situação (Geral=todas, Pendente=em aberto, Consolidado="
            "realizadas) e escopo (Unitário=só usuário logado, Geral=todos). O PDF traz resumo de receitas, despesas "
            "e saldo e a tabela completa."
        ),
        "Chat IA": (
            "Conversa com IA com histórico por usuário. Configuração global de provedor (NVIDIA NIM ou OpenRouter), "
            "modelo, API key e personalidade — alterável apenas por administradores."
        ),
        "Usuários": "Apenas administradores: CRUD de usuários, ativar/desativar, definir admin.",
        "Extras": "Tema claro/escuro com botão de alternar; instalável como PWA no Android; backup automático no servidor.",
    },
    "regras": [
        "Mês de referência do dashboard e dos relatórios por vencimento (due_date).",
        "Movimentação realizada/paga tem realized_at preenchido; em aberto não tem.",
        "Receita/despesa é definida pelo tipo da conta caixa vinculada.",
        "Saldo do mês = receitas realizadas - despesas pagas.",
        "Contas caixa com movimentações não podem ser excluídas; usuários com movimentações não podem ser excluídos.",
    ],
}


TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_system_overview",
            "description": "Retorna a visão geral do sistema Meu Financeiro: telas, funcionalidades, regras de negócio.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_dashboard_summary",
            "description": (
                "Retorna o resumo do dashboard de um mês: cards (saldo, crédito recebido/a receber, despesas pagas/"
                "falta pagar, percentuais, variação) e despesas por conta caixa."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "month": {"type": "string", "description": "Mês no formato YYYY-MM. Se omitido, usa o mês atual."},
                    "scope": {
                        "type": "string",
                        "enum": ["general", "individual"],
                        "description": "general = todos os usuários (padrão); individual = apenas o usuário logado.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_movements",
            "description": "Consulta movimentações financeiras com filtros e retorna totais (receitas, despesas, saldo) e a lista.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_date": {"type": "string", "description": "Data inicial YYYY-MM-DD (inclusive)."},
                    "end_date": {"type": "string", "description": "Data final YYYY-MM-DD (inclusive)."},
                    "date_basis": {
                        "type": "string",
                        "enum": ["due_date", "movement_date", "payment_date"],
                        "description": "Qual data o período filtra: due_date (vencimento, padrão), movement_date (lançamento), payment_date (pagamento/realização).",
                    },
                    "status": {
                        "type": "string",
                        "enum": ["all", "pending", "settled"],
                        "description": "all = todas (padrão), pending = em aberto, settled = realizadas/pagas.",
                    },
                    "kind": {
                        "type": "string",
                        "enum": ["all", "despesa", "receita"],
                        "description": "Filtra por tipo: despesa ou receita. Padrão all.",
                    },
                    "account_name": {"type": "string", "description": "Filtra por nome (parcial) da conta caixa."},
                    "search": {"type": "string", "description": "Busca parcial na descrição."},
                    "scope": {
                        "type": "string",
                        "enum": ["general", "individual"],
                        "description": "general = todos (padrão); individual = apenas usuário logado.",
                    },
                    "limit": {"type": "integer", "description": "Máximo de registros na lista (padrão 50, máximo 100)."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_category_totals",
            "description": "Totais de receitas/despesas agrupados por conta caixa em um período.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_date": {"type": "string", "description": "Data inicial YYYY-MM-DD."},
                    "end_date": {"type": "string", "description": "Data final YYYY-MM-DD."},
                    "date_basis": {
                        "type": "string",
                        "enum": ["due_date", "movement_date", "payment_date"],
                        "description": "Data usada pelo período. Padrão due_date.",
                    },
                    "status": {"type": "string", "enum": ["all", "pending", "settled"]},
                    "scope": {"type": "string", "enum": ["general", "individual"]},
                },
                "required": ["start_date", "end_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_caixa_accounts",
            "description": "Lista as contas caixa cadastradas (nome, tipo receita/despesa, fixa/variável, ativa).",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["all", "despesa", "receita"]},
                    "active_only": {"type": "boolean", "description": "Se verdadeiro, retorna apenas contas ativas."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_users",
            "description": "Lista os usuários do sistema (nome, login, admin, ativo).",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


WRITE_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "create_movement",
            "description": (
                "PROPÕE a criação de uma movimentação (receita/despesa). Não executa na hora: o usuário precisa "
                "confirmar na tela. Consulte antes list_caixa_accounts/list_users para usar IDs corretos."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "description": {"type": "string", "description": "Descrição da movimentação."},
                    "amount": {"type": "number", "description": "Valor em reais (> 0)."},
                    "caixa_account_id": {"type": "integer", "description": "ID da conta caixa."},
                    "movement_date": {"type": "string", "description": "Data do registro YYYY-MM-DD."},
                    "due_date": {"type": "string", "description": "Data de vencimento YYYY-MM-DD (mês de referência)."},
                    "user_id": {"type": "integer", "description": "ID do responsável (padrão: usuário logado)."},
                    "is_realized": {"type": "boolean", "description": "true se já paga/recebida; padrão false."},
                },
                "required": ["description", "amount", "caixa_account_id", "movement_date", "due_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_movement",
            "description": "PROPÕE a alteração de uma movimentação existente (requer confirmação do usuário na tela).",
            "parameters": {
                "type": "object",
                "properties": {
                    "movement_id": {"type": "integer", "description": "ID da movimentação."},
                    "description": {"type": "string"},
                    "amount": {"type": "number"},
                    "caixa_account_id": {"type": "integer"},
                    "movement_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "due_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "user_id": {"type": "integer"},
                    "is_realized": {"type": "boolean"},
                },
                "required": ["movement_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_movement_realized",
            "description": "PROPÕE marcar/desmarcar uma movimentação como realizada/paga (requer confirmação do usuário).",
            "parameters": {
                "type": "object",
                "properties": {
                    "movement_id": {"type": "integer", "description": "ID da movimentação."},
                    "is_realized": {"type": "boolean", "description": "true = realizada/paga; false = em aberto."},
                },
                "required": ["movement_id", "is_realized"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_movement",
            "description": "PROPÕE excluir uma movimentação (requer confirmação do usuário na tela).",
            "parameters": {
                "type": "object",
                "properties": {"movement_id": {"type": "integer", "description": "ID da movimentação."}},
                "required": ["movement_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_caixa_account",
            "description": "PROPÕE criar uma conta caixa (categoria). Requer confirmação do usuário na tela.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "kind": {"type": "string", "enum": ["despesa", "receita"]},
                    "expense_type": {
                        "type": "string",
                        "enum": ["fixa", "variavel"],
                        "description": "Obrigatório quando kind = despesa; ignorar para receita.",
                    },
                    "color": {"type": "string", "description": "Cor opcional em hex (ex.: #1f7a5c)."},
                    "active": {"type": "boolean", "description": "Padrão true."},
                },
                "required": ["name", "kind"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_caixa_account",
            "description": "PROPÕE alterar uma conta caixa existente (requer confirmação do usuário na tela).",
            "parameters": {
                "type": "object",
                "properties": {
                    "caixa_account_id": {"type": "integer"},
                    "name": {"type": "string"},
                    "kind": {"type": "string", "enum": ["despesa", "receita"]},
                    "expense_type": {"type": "string", "enum": ["fixa", "variavel"]},
                    "color": {"type": "string"},
                    "active": {"type": "boolean"},
                },
                "required": ["caixa_account_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_caixa_account",
            "description": "PROPÕE excluir uma conta caixa sem movimentações (requer confirmação do usuário).",
            "parameters": {
                "type": "object",
                "properties": {"caixa_account_id": {"type": "integer"}},
                "required": ["caixa_account_id"],
            },
        },
    },
]

WRITE_TOOL_NAMES = frozenset(tool["function"]["name"] for tool in WRITE_TOOLS)
TOOLS.extend(WRITE_TOOLS)


def _parse_date(value: Any, label: str) -> date | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise ValueError(f"{label} deve estar no formato YYYY-MM-DD.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{label} inválida (use YYYY-MM-DD).") from exc


def _movement_query(user_id: int, args: dict[str, Any]):
    scope = str(args.get("scope") or "general").strip().lower()
    if scope not in {"general", "individual"}:
        raise ValueError("scope deve ser 'general' ou 'individual'.")
    basis = str(args.get("date_basis") or "due_date").strip().lower()
    if basis not in {"due_date", "movement_date", "payment_date"}:
        raise ValueError("date_basis deve ser 'due_date', 'movement_date' ou 'payment_date'.")

    query = (
        db.session.query(Movement, CaixaAccount, User)
        .join(CaixaAccount, Movement.caixa_account_id == CaixaAccount.id)
        .join(User, Movement.user_id == User.id)
    )

    if scope == "individual":
        query = query.filter(Movement.user_id == user_id)

    start = _parse_date(args.get("start_date"), "start_date")
    end = _parse_date(args.get("end_date"), "end_date")
    if start and end and start > end:
        raise ValueError("start_date deve ser anterior ou igual a end_date.")

    if basis == "payment_date":
        query = query.filter(Movement.realized_at.isnot(None))
        if start:
            query = query.filter(Movement.realized_at >= datetime.combine(start, time.min))
        if end:
            query = query.filter(Movement.realized_at < datetime.combine(end + timedelta(days=1), time.min))
    else:
        column = Movement.due_date if basis == "due_date" else Movement.movement_date
        if start:
            query = query.filter(column >= start)
        if end:
            query = query.filter(column <= end)

    status = str(args.get("status") or "all").strip().lower()
    if status == "pending":
        query = query.filter(Movement.is_realized.is_(False))
    elif status == "settled":
        query = query.filter(Movement.is_realized.is_(True))
    elif status != "all":
        raise ValueError("status deve ser 'all', 'pending' ou 'settled'.")

    kind = str(args.get("kind") or "all").strip().lower()
    if kind in {"despesa", "receita"}:
        query = query.filter(CaixaAccount.kind == kind)
    elif kind != "all":
        raise ValueError("kind deve ser 'all', 'despesa' ou 'receita'.")

    account_name = str(args.get("account_name") or "").strip()
    if account_name:
        query = query.filter(CaixaAccount.name.ilike(f"%{account_name}%"))

    search = str(args.get("search") or "").strip()
    if search:
        query = query.filter(Movement.description.ilike(f"%{search}%"))

    return query, basis, scope


def _row_basis_date(movement: Movement, basis: str) -> date | None:
    if basis == "payment_date":
        return movement.realized_at.date() if movement.realized_at else None
    if basis == "due_date":
        return movement.due_date
    return movement.movement_date


def _tool_get_system_overview(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    return SYSTEM_OVERVIEW


def _tool_get_dashboard_summary(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    month = args.get("month")
    if month is not None:
        month = str(month).strip() or None
    scope = str(args.get("scope") or "general").strip().lower()
    if scope not in {"general", "individual"}:
        raise ValueError("scope deve ser 'general' ou 'individual'.")
    data = get_dashboard(month=month, user_id=user_id)
    return {
        "month": data["month"],
        "previous_month": data["previous_month"],
        "scope": scope,
        **data[scope],
    }


def _tool_query_movements(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    query, basis, scope = _movement_query(user_id, args)
    if basis == "payment_date":
        query = query.order_by(Movement.realized_at.asc(), Movement.id.asc())
    elif basis == "due_date":
        query = query.order_by(Movement.due_date.asc(), Movement.id.asc())
    else:
        query = query.order_by(Movement.movement_date.asc(), Movement.id.asc())

    rows = query.all()
    try:
        limit = int(args.get("limit") or 50)
    except (TypeError, ValueError):
        limit = 50
    limit = max(1, min(100, limit))

    totals = {"receitas": 0.0, "despesas": 0.0, "saldo": 0.0, "realizadas": 0.0, "em_aberto": 0.0}
    items: list[dict[str, Any]] = []
    for index, (movement, account, user) in enumerate(rows):
        amount = float(movement.amount)
        if account.kind == "receita":
            totals["receitas"] += amount
        else:
            totals["despesas"] += amount
        if movement.is_realized:
            totals["realizadas"] += amount
        else:
            totals["em_aberto"] += amount
        if index < limit:
            items.append(
                {
                    "id": movement.id,
                    "description": movement.description,
                    "account": account.name,
                    "kind": account.kind,
                    "expense_type": account.expense_type,
                    "amount": round(amount, 2),
                    "movement_date": movement.movement_date.isoformat() if movement.movement_date else None,
                    "due_date": movement.due_date.isoformat() if movement.due_date else None,
                    "payment_date": movement.realized_at.date().isoformat() if movement.realized_at else None,
                    "status": "realizada" if movement.is_realized else "em_aberto",
                    "responsible": user.name,
                    "date_in_basis": _row_basis_date(movement, basis).isoformat() if _row_basis_date(movement, basis) else None,
                }
            )

    totals["saldo"] = round(totals["receitas"] - totals["despesas"], 2)
    for key in ("receitas", "despesas", "realizadas", "em_aberto"):
        totals[key] = round(totals[key], 2)

    return {
        "filters": {
            "date_basis": basis,
            "scope": scope,
            "status": str(args.get("status") or "all"),
            "kind": str(args.get("kind") or "all"),
            "start_date": args.get("start_date"),
            "end_date": args.get("end_date"),
        },
        "total_count": len(rows),
        "returned_count": len(items),
        "truncated": len(rows) > limit,
        "totals": totals,
        "items": items,
    }


def _tool_get_category_totals(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    if not args.get("start_date") or not args.get("end_date"):
        raise ValueError("Informe start_date e end_date.")
    query, basis, scope = _movement_query(user_id, args)
    rows = query.all()
    buckets: dict[int, dict[str, Any]] = {}
    for movement, account, _ in rows:
        bucket = buckets.setdefault(
            account.id,
            {
                "account": account.name,
                "kind": account.kind,
                "expense_type": account.expense_type,
                "receitas": 0.0,
                "despesas": 0.0,
                "pago": 0.0,
                "em_aberto": 0.0,
                "total": 0.0,
                "count": 0,
            },
        )
        amount = float(movement.amount)
        bucket["receitas" if account.kind == "receita" else "despesas"] += amount
        bucket["pago" if movement.is_realized else "em_aberto"] += amount
        bucket["total"] += amount
        bucket["count"] += 1

    accounts = sorted(buckets.values(), key=lambda item: item["total"], reverse=True)
    for account in accounts:
        for key in ("receitas", "despesas", "pago", "em_aberto", "total"):
            account[key] = round(account[key], 2)

    return {
        "period": {
            "start_date": args.get("start_date"),
            "end_date": args.get("end_date"),
            "date_basis": basis,
            "scope": scope,
        },
        "count": len(rows),
        "accounts": accounts,
    }


def _tool_list_caixa_accounts(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    query = CaixaAccount.query
    kind = str(args.get("kind") or "all").strip().lower()
    if kind in {"despesa", "receita"}:
        query = query.filter(CaixaAccount.kind == kind)
    elif kind != "all":
        raise ValueError("kind deve ser 'all', 'despesa' ou 'receita'.")
    if args.get("active_only") in (True, "true", "1", 1):
        query = query.filter(CaixaAccount.active.is_(True))
    accounts = query.order_by(CaixaAccount.kind.asc(), CaixaAccount.name.asc()).all()
    return {
        "count": len(accounts),
        "accounts": [
            {
                "id": account.id,
                "name": account.name,
                "kind": account.kind,
                "expense_type": account.expense_type,
                "active": account.active,
                "color": account.color,
            }
            for account in accounts
        ],
    }


def _tool_list_users(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    users = User.query.order_by(User.name.asc()).all()
    return {
        "count": len(users),
        "users": [
            {
                "id": user.id,
                "name": user.name,
                "username": user.username,
                "is_admin": user.is_admin,
                "active": user.active,
            }
            for user in users
        ],
    }


def _as_int(value: Any, label: str) -> int:
    if value in (None, ""):
        raise ValueError(f"Informe {label}.")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} inválido.") from exc


def _as_date_required(value: Any, label: str) -> date:
    if value in (None, ""):
        raise ValueError(f"Informe {label}.")
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ValueError(f"{label} inválida (use YYYY-MM-DD).") from exc


def _as_amount(value: Any) -> Decimal:
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Valor inválido.") from exc
    if amount <= 0:
        raise ValueError("O valor deve ser maior que zero.")
    return amount


def _fmt_brl(value: Any) -> str:
    amount = Decimal(str(value)).quantize(Decimal("0.01"))
    body = f"{abs(amount):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'- ' if amount < 0 else ''}R$ {body}"


def _fmt_date(value: date | None) -> str:
    return value.strftime("%d/%m/%Y") if value else "-"


def _prepare_create_movement(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    description = str(args.get("description") or "").strip()
    if not description:
        raise ValueError("Informe a descrição da movimentação.")
    if len(description) > 255:
        raise ValueError("Descrição muito longa (máximo 255 caracteres).")
    account_id = _as_int(args.get("caixa_account_id"), "caixa_account_id")
    account = db.session.get(CaixaAccount, account_id)
    if not account:
        raise ValueError("Conta caixa não encontrada. Use list_caixa_accounts para ver os IDs.")
    if not account.active:
        raise ValueError("A conta caixa informada está inativa.")
    amount = _as_amount(args.get("amount"))
    movement_date = _as_date_required(args.get("movement_date"), "movement_date")
    due_date = _as_date_required(args.get("due_date"), "due_date")
    responsible_id = _as_int(args.get("user_id", user_id), "user_id")
    responsible = db.session.get(User, responsible_id)
    if not responsible or not responsible.active:
        raise ValueError("Responsável não encontrado ou inativo.")
    is_realized = args.get("is_realized", False)
    if not isinstance(is_realized, bool):
        raise ValueError("is_realized deve ser booleano (true/false).")
    return {
        "description": description,
        "amount": amount,
        "caixa_account_id": account.id,
        "movement_date": movement_date,
        "due_date": due_date,
        "user_id": responsible.id,
        "is_realized": is_realized,
    }


def _prepare_update_movement(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    movement_id = _as_int(args.get("movement_id"), "movement_id")
    movement = db.session.get(Movement, movement_id)
    if not movement:
        raise ValueError("Movimentação não encontrada. Use query_movements para ver os IDs.")
    changes: dict[str, Any] = {}
    if "description" in args:
        description = str(args.get("description") or "").strip()
        if not description:
            raise ValueError("A descrição não pode ficar vazia.")
        if len(description) > 255:
            raise ValueError("Descrição muito longa (máximo 255 caracteres).")
        changes["description"] = description
    if "amount" in args:
        changes["amount"] = _as_amount(args.get("amount"))
    if "caixa_account_id" in args:
        account_id = _as_int(args.get("caixa_account_id"), "caixa_account_id")
        account = db.session.get(CaixaAccount, account_id)
        if not account:
            raise ValueError("Conta caixa não encontrada.")
        if not account.active and account.id != movement.caixa_account_id:
            raise ValueError("A conta caixa informada está inativa.")
        changes["caixa_account_id"] = account.id
    if "movement_date" in args:
        changes["movement_date"] = _as_date_required(args.get("movement_date"), "movement_date")
    if "due_date" in args:
        changes["due_date"] = _as_date_required(args.get("due_date"), "due_date")
    if "user_id" in args:
        responsible_id = _as_int(args.get("user_id"), "user_id")
        responsible = db.session.get(User, responsible_id)
        if not responsible or not responsible.active:
            raise ValueError("Responsável não encontrado ou inativo.")
        changes["user_id"] = responsible.id
    if "is_realized" in args:
        if not isinstance(args.get("is_realized"), bool):
            raise ValueError("is_realized deve ser booleano (true/false).")
        changes["is_realized"] = args.get("is_realized")
    if not changes:
        raise ValueError("Informe ao menos um campo para alterar.")
    return {
        "movement_id": movement.id,
        "current_description": movement.description,
        "current_amount": float(movement.amount),
        "changes": changes,
    }


def _prepare_set_realized(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    movement_id = _as_int(args.get("movement_id"), "movement_id")
    movement = db.session.get(Movement, movement_id)
    if not movement:
        raise ValueError("Movimentação não encontrada.")
    if "is_realized" not in args or not isinstance(args.get("is_realized"), bool):
        raise ValueError("Informe is_realized como true/false.")
    return {
        "movement_id": movement.id,
        "description": movement.description,
        "is_realized": args.get("is_realized"),
    }


def _prepare_delete_movement(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    movement_id = _as_int(args.get("movement_id"), "movement_id")
    movement = db.session.get(Movement, movement_id)
    if not movement:
        raise ValueError("Movimentação não encontrada.")
    return {
        "movement_id": movement.id,
        "description": movement.description,
        "amount": float(movement.amount),
    }


def _prepare_create_caixa_account(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("name") or "").strip()
    if not name:
        raise ValueError("Informe o nome da conta caixa.")
    if len(name) > 120:
        raise ValueError("Nome muito longo (máximo 120 caracteres).")
    if CaixaAccount.query.filter_by(name=name).first():
        raise ValueError("Já existe uma conta caixa com esse nome.")
    kind = str(args.get("kind") or "").strip().lower()
    if kind not in {"despesa", "receita"}:
        raise ValueError("kind deve ser 'despesa' ou 'receita'.")
    expense_type = args.get("expense_type")
    if kind == "despesa":
        if expense_type not in {"fixa", "variavel"}:
            raise ValueError("Para despesa, expense_type deve ser 'fixa' ou 'variavel'.")
    else:
        expense_type = None
    color = str(args.get("color") or "").strip() or None
    if color and len(color) > 20:
        raise ValueError("Cor inválida.")
    active = args.get("active", True)
    if not isinstance(active, bool):
        raise ValueError("active deve ser booleano (true/false).")
    return {
        "name": name,
        "kind": kind,
        "expense_type": expense_type,
        "color": color,
        "active": active,
    }


def _prepare_update_caixa_account(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    account_id = _as_int(args.get("caixa_account_id"), "caixa_account_id")
    account = db.session.get(CaixaAccount, account_id)
    if not account:
        raise ValueError("Conta caixa não encontrada.")
    changes: dict[str, Any] = {}
    if "name" in args:
        name = str(args.get("name") or "").strip()
        if not name:
            raise ValueError("O nome não pode ficar vazio.")
        if len(name) > 120:
            raise ValueError("Nome muito longo (máximo 120 caracteres).")
        existing = CaixaAccount.query.filter(CaixaAccount.name == name, CaixaAccount.id != account.id).first()
        if existing:
            raise ValueError("Já existe uma conta caixa com esse nome.")
        changes["name"] = name
    if "kind" in args:
        kind = str(args.get("kind") or "").strip().lower()
        if kind not in {"despesa", "receita"}:
            raise ValueError("kind deve ser 'despesa' ou 'receita'.")
        changes["kind"] = kind
    final_kind = changes.get("kind", account.kind)
    if "expense_type" in args or "kind" in args:
        raw_type = args.get("expense_type", account.expense_type)
        if final_kind == "despesa":
            if raw_type not in {"fixa", "variavel"}:
                raise ValueError("Para despesa, expense_type deve ser 'fixa' ou 'variavel'.")
            changes["expense_type"] = raw_type
        else:
            changes["expense_type"] = None
    if "color" in args:
        color = str(args.get("color") or "").strip() or None
        if color and len(color) > 20:
            raise ValueError("Cor inválida.")
        changes["color"] = color
    if "active" in args:
        if not isinstance(args.get("active"), bool):
            raise ValueError("active deve ser booleano (true/false).")
        changes["active"] = args.get("active")
    if not changes:
        raise ValueError("Informe ao menos um campo para alterar.")
    return {
        "caixa_account_id": account.id,
        "current_name": account.name,
        "changes": changes,
    }


def _prepare_delete_caixa_account(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
    account_id = _as_int(args.get("caixa_account_id"), "caixa_account_id")
    account = db.session.get(CaixaAccount, account_id)
    if not account:
        raise ValueError("Conta caixa não encontrada.")
    if account.movements:
        raise ValueError("Conta caixa possui movimentações; oriente desativar em vez de excluir.")
    return {"caixa_account_id": account.id, "name": account.name, "kind": account.kind}


def _apply_create_movement(user_id: int, prepared: dict[str, Any]) -> dict[str, Any]:
    movement = Movement(
        caixa_account_id=prepared["caixa_account_id"],
        user_id=prepared["user_id"],
        description=prepared["description"],
        amount=prepared["amount"],
        movement_date=prepared["movement_date"],
        due_date=prepared["due_date"],
        is_realized=prepared["is_realized"],
        realized_at=datetime.utcnow() if prepared["is_realized"] else None,
        created_by_id=user_id,
    )
    db.session.add(movement)
    db.session.commit()
    return {
        "message": f"Movimentação \"{prepared['description']}\" criada com sucesso.",
        "movement": movement.to_dict(),
    }


def _apply_update_movement(user_id: int, prepared: dict[str, Any]) -> dict[str, Any]:
    movement = db.session.get(Movement, prepared["movement_id"])
    if not movement:
        raise ValueError("Movimentação não encontrada.")
    changes = prepared["changes"]
    for field in ("description", "amount", "caixa_account_id", "movement_date", "due_date", "user_id"):
        if field in changes:
            setattr(movement, field, changes[field])
    if "is_realized" in changes:
        movement.is_realized = changes["is_realized"]
        movement.realized_at = datetime.utcnow() if changes["is_realized"] else None
    db.session.commit()
    return {
        "message": f"Movimentação \"{movement.description}\" atualizada com sucesso.",
        "movement": movement.to_dict(),
    }


def _apply_set_realized(user_id: int, prepared: dict[str, Any]) -> dict[str, Any]:
    movement = db.session.get(Movement, prepared["movement_id"])
    if not movement:
        raise ValueError("Movimentação não encontrada.")
    movement.is_realized = prepared["is_realized"]
    movement.realized_at = datetime.utcnow() if prepared["is_realized"] else None
    db.session.commit()
    status = "realizada/paga" if movement.is_realized else "em aberto"
    return {
        "message": f"Movimentação \"{movement.description}\" marcada como {status}.",
        "movement": movement.to_dict(),
    }


def _apply_delete_movement(user_id: int, prepared: dict[str, Any]) -> dict[str, Any]:
    movement = db.session.get(Movement, prepared["movement_id"])
    if not movement:
        raise ValueError("Movimentação não encontrada.")
    description = movement.description
    db.session.delete(movement)
    db.session.commit()
    return {"message": f"Movimentação \"{description}\" excluída."}


def _apply_create_caixa_account(user_id: int, prepared: dict[str, Any]) -> dict[str, Any]:
    account = CaixaAccount(
        name=prepared["name"],
        kind=prepared["kind"],
        expense_type=prepared["expense_type"],
        color=prepared["color"],
        active=prepared["active"],
    )
    db.session.add(account)
    db.session.commit()
    return {
        "message": f"Conta caixa \"{prepared['name']}\" criada com sucesso.",
        "account": account.to_dict(),
    }


def _apply_update_caixa_account(user_id: int, prepared: dict[str, Any]) -> dict[str, Any]:
    account = db.session.get(CaixaAccount, prepared["caixa_account_id"])
    if not account:
        raise ValueError("Conta caixa não encontrada.")
    for field, value in prepared["changes"].items():
        setattr(account, field, value)
    db.session.commit()
    return {
        "message": f"Conta caixa \"{account.name}\" atualizada com sucesso.",
        "account": account.to_dict(),
    }


def _apply_delete_caixa_account(user_id: int, prepared: dict[str, Any]) -> dict[str, Any]:
    account = db.session.get(CaixaAccount, prepared["caixa_account_id"])
    if not account:
        raise ValueError("Conta caixa não encontrada.")
    name = account.name
    db.session.delete(account)
    db.session.commit()
    return {"message": f"Conta caixa \"{name}\" excluída."}


_WRITE_PREPARERS: dict[str, Callable[[int, dict[str, Any]], dict[str, Any]]] = {
    "create_movement": _prepare_create_movement,
    "update_movement": _prepare_update_movement,
    "set_movement_realized": _prepare_set_realized,
    "delete_movement": _prepare_delete_movement,
    "create_caixa_account": _prepare_create_caixa_account,
    "update_caixa_account": _prepare_update_caixa_account,
    "delete_caixa_account": _prepare_delete_caixa_account,
}

_WRITE_APPLIERS: dict[str, Callable[[int, dict[str, Any]], dict[str, Any]]] = {
    "create_movement": _apply_create_movement,
    "update_movement": _apply_update_movement,
    "set_movement_realized": _apply_set_realized,
    "delete_movement": _apply_delete_movement,
    "create_caixa_account": _apply_create_caixa_account,
    "update_caixa_account": _apply_update_caixa_account,
    "delete_caixa_account": _apply_delete_caixa_account,
}


def prepare_write_action(name: str, args: dict[str, Any], user_id: int) -> dict[str, Any]:
    preparer = _WRITE_PREPARERS.get(name)
    if not preparer:
        raise ValueError(f"Ação desconhecida: {name}")
    return preparer(user_id, args or {})


def describe_write_action(name: str, prepared: dict[str, Any]) -> str:
    if name == "create_movement":
        status = "realizada/paga" if prepared["is_realized"] else "em aberto"
        return (
            f"Criar movimentação \"{prepared['description']}\" — {_fmt_brl(prepared['amount'])}, "
            f"vence {_fmt_date(prepared['due_date'])}, {status}"
        )
    if name == "update_movement":
        changes = prepared.get("changes", {})
        parts: list[str] = []
        if "description" in changes:
            parts.append(f"descrição: \"{changes['description']}\"")
        if "amount" in changes:
            parts.append(f"valor: {_fmt_brl(changes['amount'])}")
        if "caixa_account_id" in changes:
            parts.append(f"conta caixa #{changes['caixa_account_id']}")
        if "movement_date" in changes:
            parts.append(f"data registro: {_fmt_date(changes['movement_date'])}")
        if "due_date" in changes:
            parts.append(f"vencimento: {_fmt_date(changes['due_date'])}")
        if "user_id" in changes:
            parts.append(f"responsável #{changes['user_id']}")
        if "is_realized" in changes:
            parts.append("realizada/paga" if changes["is_realized"] else "em aberto")
        return f"Alterar movimentação #{prepared['movement_id']} \"{prepared['current_description']}\" ({', '.join(parts)})"
    if name == "set_movement_realized":
        status = "realizada/paga" if prepared["is_realized"] else "em aberto"
        return f"Marcar movimentação #{prepared['movement_id']} \"{prepared['description']}\" como {status}"
    if name == "delete_movement":
        return (
            f"Excluir movimentação #{prepared['movement_id']} \"{prepared['description']}\" "
            f"({_fmt_brl(prepared['amount'])})"
        )
    if name == "create_caixa_account":
        kind = prepared["kind"]
        extra = f" {prepared['expense_type']}" if kind == "despesa" else ""
        return f"Criar conta caixa \"{prepared['name']}\" ({kind}{extra})"
    if name == "update_caixa_account":
        changes = prepared.get("changes", {})
        parts = []
        for field, value in changes.items():
            if field == "expense_type":
                continue
            if field == "active":
                parts.append("ativa" if value else "inativa")
            elif field == "kind":
                parts.append(f"tipo: {value}")
            else:
                parts.append(f"{field}: {value}")
        if "expense_type" in changes and prepared.get("changes", {}).get("kind", "") == "despesa":
            parts.append(f"classificação: {changes['expense_type']}")
        return f"Alterar conta caixa #{prepared['caixa_account_id']} \"{prepared['current_name']}\" ({', '.join(parts)})"
    if name == "delete_caixa_account":
        return f"Excluir conta caixa #{prepared['caixa_account_id']} \"{prepared['name']}\""
    return name


def _write_handler(name: str) -> Callable[[int, dict[str, Any]], dict[str, Any]]:
    def handler(user_id: int, args: dict[str, Any]) -> dict[str, Any]:
        prepared = prepare_write_action(name, args, user_id)
        return _WRITE_APPLIERS[name](user_id, prepared)

    return handler


_HANDLERS: dict[str, Callable[[int, dict[str, Any]], Any]] = {
    "get_system_overview": _tool_get_system_overview,
    "get_dashboard_summary": _tool_get_dashboard_summary,
    "query_movements": _tool_query_movements,
    "get_category_totals": _tool_get_category_totals,
    "list_caixa_accounts": _tool_list_caixa_accounts,
    "list_users": _tool_list_users,
}

for _write_name in WRITE_TOOL_NAMES:
    _HANDLERS[_write_name] = _write_handler(_write_name)


def execute_tool(name: str, args: dict[str, Any], *, user_id: int) -> Any:
    handler = _HANDLERS.get(name)
    if not handler:
        return {"error": f"Ferramenta desconhecida: {name}"}
    try:
        return handler(user_id, args or {})
    except ValueError as exc:
        return {"error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - erro deve voltar para o modelo
        return {"error": f"Erro ao consultar os dados: {exc}"}
