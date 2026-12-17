from __future__ import annotations

from flask import Blueprint, request, jsonify
from flask_login import login_required

from ..extensions import db
from ..models import CaixaAccount

bp = Blueprint("caixa_accounts", __name__)


@bp.get("")
@login_required
def list_accounts():
    kind = request.args.get("kind")
    active = request.args.get("active")
    query = CaixaAccount.query
    if kind in {"despesa", "receita"}:
        query = query.filter_by(kind=kind)
    if active is not None:
        if active.lower() in {"true", "1", "yes"}:
            query = query.filter_by(active=True)
        elif active.lower() in {"false", "0", "no"}:
            query = query.filter_by(active=False)
    items = query.order_by(CaixaAccount.kind.asc(), CaixaAccount.name.asc()).all()
    return jsonify({"items": [a.to_dict() for a in items]})


@bp.post("")
@login_required
def create_account():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    kind = (data.get("kind") or "").strip().lower()
    expense_type = data.get("expense_type")
    color = (data.get("color") or "").strip() or None
    active = bool(data.get("active", True))

    if not name:
        return jsonify({"error": "Nome é obrigatório."}), 400
    if kind not in {"despesa", "receita"}:
        return jsonify({"error": "Tipo deve ser 'despesa' ou 'receita'."}), 400
    if kind == "despesa":
        if expense_type not in {"fixa", "variavel"}:
            return jsonify({"error": "Despesa deve ser classificada como 'fixa' ou 'variavel'."}), 400
    else:
        expense_type = None
    if CaixaAccount.query.filter_by(name=name).first():
        return jsonify({"error": "Já existe uma conta caixa com esse nome."}), 409

    account = CaixaAccount(name=name, kind=kind, expense_type=expense_type, color=color, active=active)
    db.session.add(account)
    db.session.commit()
    return jsonify({"account": account.to_dict()}), 201


@bp.put("/<int:account_id>")
@login_required
def update_account(account_id: int):
    account = db.session.get(CaixaAccount, account_id)
    if not account:
        return jsonify({"error": "Conta caixa não encontrada."}), 404
    data = request.get_json(silent=True) or {}

    if "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            return jsonify({"error": "Nome é obrigatório."}), 400
        existing = CaixaAccount.query.filter(CaixaAccount.name == name, CaixaAccount.id != account.id).first()
        if existing:
            return jsonify({"error": "Já existe uma conta caixa com esse nome."}), 409
        account.name = name

    if "kind" in data:
        kind = (data.get("kind") or "").strip().lower()
        if kind not in {"despesa", "receita"}:
            return jsonify({"error": "Tipo deve ser 'despesa' ou 'receita'."}), 400
        account.kind = kind

    # Re-evaluate expense_type against final kind
    if "expense_type" in data or "kind" in data:
        expense_type = data.get("expense_type", account.expense_type)
        if account.kind == "despesa":
            if expense_type not in {"fixa", "variavel"}:
                return jsonify({"error": "Despesa deve ser classificada como 'fixa' ou 'variavel'."}), 400
            account.expense_type = expense_type
        else:
            account.expense_type = None

    if "color" in data:
        account.color = (data.get("color") or "").strip() or None
    if "active" in data:
        account.active = bool(data["active"])

    db.session.commit()
    return jsonify({"account": account.to_dict()})


@bp.delete("/<int:account_id>")
@login_required
def delete_account(account_id: int):
    account = db.session.get(CaixaAccount, account_id)
    if not account:
        return jsonify({"error": "Conta caixa não encontrada."}), 404
    if account.movements:
        return jsonify({"error": "Conta caixa possui movimentações. Desative-a em vez de excluir."}), 409
    db.session.delete(account)
    db.session.commit()
    return jsonify({"ok": True})
