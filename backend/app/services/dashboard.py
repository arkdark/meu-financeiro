from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, case

from ..extensions import db
from ..models import Movement, CaixaAccount


def _month_range(month_str: str | None) -> tuple[date, date, date]:
    """Return (start, end_exclusive, start_date) for YYYY-MM; defaults to current month."""
    today = date.today()
    if month_str:
        try:
            year_s, month_s = month_str.split("-", 1)
            year, month = int(year_s), int(month_s)
            start = date(year, month, 1)
        except Exception as exc:
            raise ValueError("month inválido. Use YYYY-MM.") from exc
    else:
        start = date(today.year, today.month, 1)
    if start.month == 12:
        end = date(start.year + 1, 1, 1)
    else:
        end = date(start.year, start.month + 1, 1)
    return start, end, start


def _prev_month_start(start: date) -> date:
    if start.month == 1:
        return date(start.year - 1, 12, 1)
    return date(start.year, start.month - 1, 1)


def _as_float(value: Decimal | int | float | None) -> float:
    if value is None:
        return 0.0
    return float(value)


def _sum_movements(*, start: date, end: date, kind: str, realized: bool, user_id: int | None) -> Decimal:
    q = (
        db.session.query(func.coalesce(func.sum(Movement.amount), 0))
        .join(CaixaAccount, Movement.caixa_account_id == CaixaAccount.id)
        .filter(
            Movement.due_date >= start,
            Movement.due_date < end,
            CaixaAccount.kind == kind,
            Movement.is_realized.is_(realized),
        )
    )
    if user_id is not None:
        q = q.filter(Movement.user_id == user_id)
    return q.scalar() or Decimal("0")


def _expense_totals(*, start: date, end: date, user_id: int | None) -> tuple[Decimal, Decimal]:
    """Return (paid, open) for expense movements in range."""
    paid = _sum_movements(start=start, end=end, kind="despesa", realized=True, user_id=user_id)
    open_ = _sum_movements(start=start, end=end, kind="despesa", realized=False, user_id=user_id)
    return paid, open_


def _build_scope(*, start: date, end: date, user_id: int | None) -> dict[str, Any]:
    prev_start = _prev_month_start(start)
    prev_end = start

    credit_received = _sum_movements(start=start, end=end, kind="receita", realized=True, user_id=user_id)
    credit_to_receive = _sum_movements(start=start, end=end, kind="receita", realized=False, user_id=user_id)
    expenses_paid, expenses_open = _expense_totals(start=start, end=end, user_id=user_id)

    prev_expenses_paid, prev_expenses_open = _expense_totals(start=prev_start, end=prev_end, user_id=user_id)

    total_previsto_atual = expenses_paid + expenses_open
    total_previsto_anterior = prev_expenses_paid + prev_expenses_open

    if total_previsto_anterior == 0:
        expense_change_pct = None if total_previsto_atual == 0 else 100.0
    else:
        expense_change_pct = float(((total_previsto_atual / total_previsto_anterior) - Decimal("1")) * 100)

    wallet_balance = credit_received - expenses_paid

    # Per expense account (include accounts that have any movement in current or previous month for this scope)
    current_rows = (
        db.session.query(
            CaixaAccount.id.label("account_id"),
            CaixaAccount.name.label("name"),
            CaixaAccount.color.label("color"),
            CaixaAccount.expense_type.label("expense_type"),
            func.coalesce(
                func.sum(case((Movement.is_realized.is_(True), Movement.amount), else_=0)), 0
            ).label("paid"),
            func.coalesce(
                func.sum(case((Movement.is_realized.is_(False), Movement.amount), else_=0)), 0
            ).label("open"),
        )
        .join(Movement, Movement.caixa_account_id == CaixaAccount.id)
        .filter(
            CaixaAccount.kind == "despesa",
            Movement.due_date >= start,
            Movement.due_date < end,
        )
    )
    prev_rows = (
        db.session.query(
            CaixaAccount.id.label("account_id"),
            func.coalesce(
                func.sum(case((Movement.is_realized.is_(True), Movement.amount), else_=0)), 0
            ).label("prev_paid"),
            func.coalesce(
                func.sum(case((Movement.is_realized.is_(False), Movement.amount), else_=0)), 0
            ).label("prev_open"),
        )
        .join(Movement, Movement.caixa_account_id == CaixaAccount.id)
        .filter(
            CaixaAccount.kind == "despesa",
            Movement.due_date >= prev_start,
            Movement.due_date < prev_end,
        )
    )
    if user_id is not None:
        current_rows = current_rows.filter(Movement.user_id == user_id)
        prev_rows = prev_rows.filter(Movement.user_id == user_id)

    current_rows = current_rows.group_by(CaixaAccount.id, CaixaAccount.name, CaixaAccount.color, CaixaAccount.expense_type).all()
    prev_rows = prev_rows.group_by(CaixaAccount.id).all()

    prev_map = {r.account_id: r for r in prev_rows}
    accounts: dict[int, dict[str, Any]] = {}

    for r in current_rows:
        prev = prev_map.get(r.account_id)
        accounts[r.account_id] = {
            "account_id": r.account_id,
            "name": r.name,
            "color": r.color,
            "expense_type": r.expense_type,
            "paid": _as_float(r.paid),
            "open": _as_float(r.open),
            "prev_paid": _as_float(prev.prev_paid) if prev else 0.0,
            "prev_open": _as_float(prev.prev_open) if prev else 0.0,
        }

    # include accounts that only have previous-month data (so comparison is visible)
    missing_prev_ids = [aid for aid in prev_map.keys() if aid not in accounts]
    if missing_prev_ids:
        prev_accounts = CaixaAccount.query.filter(CaixaAccount.id.in_(missing_prev_ids)).all()
        for acc in prev_accounts:
            prev = prev_map[acc.id]
            accounts[acc.id] = {
                "account_id": acc.id,
                "name": acc.name,
                "color": acc.color,
                "expense_type": acc.expense_type,
                "paid": 0.0,
                "open": 0.0,
                "prev_paid": _as_float(prev.prev_paid),
                "prev_open": _as_float(prev.prev_open),
            }

    expense_by_account = sorted(
        accounts.values(),
        key=lambda x: (x["paid"] + x["open"], x["paid"]),
        reverse=True,
    )

    return {
        "cards": {
            "wallet_balance": _as_float(wallet_balance),
            "credit_received": _as_float(credit_received),
            "credit_to_receive": _as_float(credit_to_receive),
            "expenses_paid": _as_float(expenses_paid),
            "expenses_open": _as_float(expenses_open),
            "expense_change_pct": round(expense_change_pct, 2) if expense_change_pct is not None else None,
            "total_previsto_atual": _as_float(total_previsto_atual),
            "total_previsto_anterior": _as_float(total_previsto_anterior),
        },
        "expense_by_account": expense_by_account,
    }


def get_dashboard(*, month: str | None, user_id: int) -> dict[str, Any]:
    start, end, start_date = _month_range(month)
    prev_start = _prev_month_start(start)
    return {
        "month": start_date.strftime("%Y-%m"),
        "previous_month": prev_start.strftime("%Y-%m"),
        "individual": _build_scope(start=start, end=end, user_id=user_id),
        "general": _build_scope(start=start, end=end, user_id=None),
    }
