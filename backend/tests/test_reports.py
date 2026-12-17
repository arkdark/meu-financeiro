from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from app.api.reports import _fetch_movements
from app.extensions import db
from app.models import CaixaAccount, Movement, User


def _seed(app, admin_id: int):
    with app.app_context():
        receita = CaixaAccount(name="Salário", kind="receita", expense_type=None)
        despesa = CaixaAccount(name="Mercado", kind="despesa", expense_type="variavel")
        db.session.add_all([receita, despesa])
        db.session.commit()

        movements = [
            Movement(
                caixa_account_id=receita.id,
                user_id=admin_id,
                description="Salário dezembro",
                amount=Decimal("5000.00"),
                movement_date=date(2026, 12, 5),
                due_date=date(2026, 12, 5),
                is_realized=True,
                realized_at=datetime(2026, 12, 5, 10, 0),
            ),
            Movement(
                caixa_account_id=despesa.id,
                user_id=admin_id,
                description="Mercado",
                amount=Decimal("300.00"),
                movement_date=date(2026, 12, 10),
                due_date=date(2026, 12, 12),
                is_realized=False,
                realized_at=None,
            ),
            Movement(
                caixa_account_id=despesa.id,
                user_id=admin_id,
                description="Mercado novembro",
                amount=Decimal("200.00"),
                movement_date=date(2026, 11, 10),
                due_date=date(2026, 11, 12),
                is_realized=True,
                realized_at=datetime(2026, 11, 12, 9, 0),
            ),
        ]
        db.session.add_all(movements)
        db.session.commit()


def test_statement_pdf_requires_login(client):
    resp = client.get("/api/reports/statement.pdf?start=2026-12-01&end=2026-12-31")
    assert resp.status_code == 401


def test_statement_pdf_returns_pdf(client, app, logged_admin):
    _seed(app, logged_admin)
    resp = client.get("/api/reports/statement.pdf?start=2026-12-01&end=2026-12-31&basis=due_date&status=all")
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    assert resp.data.startswith(b"%PDF")
    assert "extrato-20261201-20261231.pdf" in resp.headers.get("Content-Disposition", "")


def test_statement_pdf_filters(client, app, logged_admin):
    _seed(app, logged_admin)
    # apenas pendentes no período de vencimento de dezembro
    resp = client.get("/api/reports/statement.pdf?start=2026-12-01&end=2026-12-31&basis=due_date&status=pending")
    assert resp.status_code == 200
    assert resp.data.startswith(b"%PDF")

    # data de pagamento: apenas realizadas com realized_at no período
    resp = client.get("/api/reports/statement.pdf?start=2026-12-01&end=2026-12-31&basis=payment_date&status=settled")
    assert resp.status_code == 200
    assert resp.data.startswith(b"%PDF")


def test_statement_pdf_scope(client, app, logged_admin):
    _seed(app, logged_admin)
    with app.app_context():
        other = User(name="Maria", username="maria", is_admin=False, active=True)
        other.set_password("secret123")
        db.session.add(other)
        db.session.commit()
        mercado = CaixaAccount.query.filter_by(name="Mercado").first()
        db.session.add(
            Movement(
                caixa_account_id=mercado.id,
                user_id=other.id,
                description="Compra da Maria",
                amount=Decimal("50.00"),
                movement_date=date(2026, 12, 15),
                due_date=date(2026, 12, 15),
                is_realized=False,
            )
        )
        db.session.commit()
        other_id = other.id

        start, end = date(2026, 12, 1), date(2026, 12, 31)
        individual_rows = _fetch_movements(start=start, end=end, basis="due_date", status="all", user_id=logged_admin)
        general_rows = _fetch_movements(start=start, end=end, basis="due_date", status="all", user_id=None)
        assert len(individual_rows) == 2
        assert len(general_rows) == 3
        assert all(m.user_id == logged_admin for m, _, _ in individual_rows)
        assert any(m.user_id == other_id for m, _, _ in general_rows)

    resp = client.get(
        "/api/reports/statement.pdf?start=2026-12-01&end=2026-12-31&basis=due_date&status=all&scope=individual"
    )
    assert resp.status_code == 200
    assert resp.data.startswith(b"%PDF")

    resp = client.get(
        "/api/reports/statement.pdf?start=2026-12-01&end=2026-12-31&basis=due_date&status=all&scope=general"
    )
    assert resp.status_code == 200
    assert resp.data.startswith(b"%PDF")

    resp = client.get(
        "/api/reports/statement.pdf?start=2026-12-01&end=2026-12-31&basis=due_date&status=all&scope=invalid"
    )
    assert resp.status_code == 400


def test_statement_pdf_validation(client, logged_admin):
    resp = client.get("/api/reports/statement.pdf?start=2026-12-31&end=2026-12-01&basis=due_date&status=all")
    assert resp.status_code == 400
    resp = client.get("/api/reports/statement.pdf?start=2026-12-01&end=2026-12-31&basis=invalid&status=all")
    assert resp.status_code == 400
    resp = client.get("/api/reports/statement.pdf?basis=due_date&status=all")
    assert resp.status_code == 400
