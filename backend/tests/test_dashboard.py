from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.extensions import db
from app.models import User, CaixaAccount, Movement


def _add_movement(*, account, user_id, amount, due_date, is_realized, description="m"):
    m = Movement(
        caixa_account_id=account.id,
        user_id=user_id,
        description=description,
        amount=Decimal(str(amount)),
        movement_date=due_date,
        due_date=due_date,
        is_realized=is_realized,
        realized_at=None,
    )
    db.session.add(m)
    return m


def test_dashboard_calculations(client, app, logged_admin, admin_user):
    with app.app_context():
        # another user for "geral"
        other = User(name="Outro", username="outro", is_admin=False, active=True)
        other.set_password("secret123")
        db.session.add(other)
        db.session.commit()
        other_id = other.id

        salario = CaixaAccount(name="Salário", kind="receita", expense_type=None)
        moradia = CaixaAccount(name="Moradia", kind="despesa", expense_type="fixa")
        mercado = CaixaAccount(name="Mercado", kind="despesa", expense_type="variavel")
        db.session.add_all([salario, moradia, mercado])
        db.session.commit()

        # Current month: 2026-12
        _add_movement(account=salario, user_id=admin_user, amount=5000, due_date=date(2026, 12, 5), is_realized=True, description="salario")
        _add_movement(account=salario, user_id=admin_user, amount=1000, due_date=date(2026, 12, 20), is_realized=False, description="bonus")
        _add_movement(account=moradia, user_id=admin_user, amount=1500, due_date=date(2026, 12, 10), is_realized=True, description="aluguel")
        _add_movement(account=mercado, user_id=admin_user, amount=300, due_date=date(2026, 12, 12), is_realized=False, description="mercado")
        # other user's movement (counts in general only)
        _add_movement(account=moradia, user_id=other_id, amount=200, due_date=date(2026, 12, 11), is_realized=True, description="luz")

        # Previous month: 2026-11 (for comparison)
        _add_movement(account=moradia, user_id=admin_user, amount=1000, due_date=date(2026, 11, 10), is_realized=True, description="aluguel nov")
        _add_movement(account=mercado, user_id=admin_user, amount=500, due_date=date(2026, 11, 12), is_realized=False, description="mercado nov")
        db.session.commit()

    resp = client.get("/api/dashboard?month=2026-12")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["month"] == "2026-12"
    assert data["previous_month"] == "2026-11"

    ind = data["individual"]["cards"]
    assert ind["credit_received"] == 5000.0
    assert ind["credit_to_receive"] == 1000.0
    assert ind["expenses_paid"] == 1500.0
    assert ind["expenses_open"] == 300.0
    assert ind["wallet_balance"] == 3500.0  # 5000 - 1500
    # total previsto atual = 1800, anterior = 1500 => +20%
    assert ind["expense_change_pct"] == 20.0

    gen = data["general"]["cards"]
    assert gen["expenses_paid"] == 1700.0  # +200 do outro
    assert gen["wallet_balance"] == 3300.0  # 5000 - 1700

    # expense_by_account includes previous-month-only? no, both have current month entries
    accounts = {a["name"]: a for a in data["individual"]["expense_by_account"]}
    assert accounts["Moradia"]["paid"] == 1500.0
    assert accounts["Moradia"]["prev_paid"] == 1000.0
    assert accounts["Mercado"]["open"] == 300.0
    assert accounts["Mercado"]["prev_open"] == 500.0
