from __future__ import annotations

from datetime import datetime, date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user

from ..extensions import db
from ..models import Movement, CaixaAccount, User

bp = Blueprint("movements", __name__)


def _parse_date(value: str | None, field: str) -> date:
    if not value:
        raise ValueError(f"{field} é obrigatório.")
    try:
        return date.fromisoformat(value)
    except ValueError as e:
        raise ValueError(f"{field} inválida. Use YYYY-MM-DD.") from e


def _parse_month(value: str | None) -> tuple[date, date] | None:
    if not value:
        return None
    try:
        year_s, month_s = value.split("-", 1)
        year, month = int(year_s), int(month_s)
        start = date(year, month, 1)
        if month == 12:
            end = date(year + 1, 1, 1)
        else:
            end = date(year, month + 1, 1)
        return start, end
    except Exception as e:
        raise ValueError("month inválido. Use YYYY-MM.") from e


def _movement_payload(data: dict, *, partial: bool = False, existing_account_id: int | None = None) -> dict:
    payload = {}

    if not partial or "caixa_account_id" in data:
        raw = data.get("caixa_account_id")
        if raw is None:
            raise ValueError("Conta caixa é obrigatória.")
        try:
            account_id = int(raw)
        except (TypeError, ValueError) as e:
            raise ValueError("Conta caixa inválida.") from e
        account = db.session.get(CaixaAccount, account_id)
        if not account:
            raise ValueError("Conta caixa não encontrada.")
        # block assigning a NEW inactive account; allow keeping an already-linked inactive account on edit
        if not account.active and account_id != existing_account_id:
            raise ValueError("Conta caixa inativa.")
        payload["caixa_account"] = account
        payload["caixa_account_id"] = account.id

    if not partial or "user_id" in data:
        raw = data.get("user_id", current_user.id)
        try:
            user_id = int(raw)
        except (TypeError, ValueError) as e:
            raise ValueError("Responsável inválido.") from e
        user = db.session.get(User, user_id)
        if not user or not user.active:
            raise ValueError("Responsável inválido ou inativo.")
        payload["user_id"] = user.id

    if not partial or "description" in data:
        description = (data.get("description") or "").strip()
        if not description:
            raise ValueError("Descrição é obrigatória.")
        payload["description"] = description

    if not partial or "amount" in data:
        raw = data.get("amount")
        try:
            amount = Decimal(str(raw))
        except (InvalidOperation, TypeError, ValueError) as e:
            raise ValueError("Valor inválido.") from e
        if amount <= 0:
            raise ValueError("Valor deve ser maior que zero.")
        payload["amount"] = amount.quantize(Decimal("0.01"))

    if not partial or "movement_date" in data:
        payload["movement_date"] = _parse_date(data.get("movement_date"), "Data da movimentação")
    if not partial or "due_date" in data:
        payload["due_date"] = _parse_date(data.get("due_date"), "Data de vencimento")

    if not partial or "is_realized" in data:
        is_realized = bool(data.get("is_realized", False))
        payload["is_realized"] = is_realized
        if is_realized:
            realized_at = data.get("realized_at")
            if realized_at:
                try:
                    payload["realized_at"] = datetime.fromisoformat(realized_at)
                except ValueError:
                    payload["realized_at"] = datetime.utcnow()
            else:
                payload["realized_at"] = datetime.utcnow()
        else:
            payload["realized_at"] = None

    return payload


@bp.get("")
@login_required
def list_movements():
    query = Movement.query.join(CaixaAccount).join(User, Movement.user_id == User.id)

    month = request.args.get("month")
    if month:
        try:
            start, end = _parse_month(month)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        query = query.filter(Movement.due_date >= start, Movement.due_date < end)

    user_id = request.args.get("user_id")
    if user_id:
        try:
            query = query.filter(Movement.user_id == int(user_id))
        except ValueError:
            return jsonify({"error": "user_id inválido."}), 400

    caixa_account_id = request.args.get("caixa_account_id")
    if caixa_account_id:
        try:
            query = query.filter(Movement.caixa_account_id == int(caixa_account_id))
        except ValueError:
            return jsonify({"error": "caixa_account_id inválido."}), 400

    kind = request.args.get("kind")
    if kind in {"despesa", "receita"}:
        query = query.filter(CaixaAccount.kind == kind)

    status = request.args.get("status")
    if status == "realizada":
        query = query.filter(Movement.is_realized.is_(True))
    elif status == "aberta":
        query = query.filter(Movement.is_realized.is_(False))

    q = (request.args.get("q") or "").strip()
    if q:
        like = f"%{q}%"
        query = query.filter(Movement.description.ilike(like))

    query = query.order_by(Movement.due_date.desc(), Movement.id.desc())

    try:
        page = max(int(request.args.get("page", 1)), 1)
        per_page = min(max(int(request.args.get("per_page", 50)), 1), 200)
    except ValueError:
        return jsonify({"error": "Paginação inválida."}), 400

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        "items": [m.to_dict() for m in pagination.items],
        "page": page,
        "per_page": per_page,
        "total": pagination.total,
        "pages": pagination.pages,
    })


@bp.post("")
@login_required
def create_movement():
    data = request.get_json(silent=True) or {}
    try:
        payload = _movement_payload(data, partial=False)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    movement = Movement(
        caixa_account_id=payload["caixa_account_id"],
        user_id=payload["user_id"],
        description=payload["description"],
        amount=payload["amount"],
        movement_date=payload["movement_date"],
        due_date=payload["due_date"],
        is_realized=payload["is_realized"],
        realized_at=payload["realized_at"],
        created_by_id=current_user.id,
    )
    db.session.add(movement)
    db.session.commit()
    return jsonify({"movement": movement.to_dict()}), 201


@bp.put("/<int:movement_id>")
@login_required
def update_movement(movement_id: int):
    movement = db.session.get(Movement, movement_id)
    if not movement:
        return jsonify({"error": "Movimentação não encontrada."}), 404
    data = request.get_json(silent=True) or {}
    try:
        payload = _movement_payload({**{
            "caixa_account_id": movement.caixa_account_id,
            "user_id": movement.user_id,
            "description": movement.description,
            "amount": str(movement.amount),
            "movement_date": movement.movement_date.isoformat(),
            "due_date": movement.due_date.isoformat(),
            "is_realized": movement.is_realized,
        }, **data}, partial=False, existing_account_id=movement.caixa_account_id)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    movement.caixa_account_id = payload["caixa_account_id"]
    movement.user_id = payload["user_id"]
    movement.description = payload["description"]
    movement.amount = payload["amount"]
    movement.movement_date = payload["movement_date"]
    movement.due_date = payload["due_date"]
    # handle realized toggle carefully
    if "is_realized" in data:
        movement.is_realized = payload["is_realized"]
        movement.realized_at = payload["realized_at"]
    db.session.commit()
    return jsonify({"movement": movement.to_dict()})


@bp.patch("/<int:movement_id>/realized")
@login_required
def toggle_realized(movement_id: int):
    movement = db.session.get(Movement, movement_id)
    if not movement:
        return jsonify({"error": "Movimentação não encontrada."}), 404
    data = request.get_json(silent=True) or {}
    if "is_realized" not in data:
        return jsonify({"error": "Campo is_realized é obrigatório."}), 400
    movement.is_realized = bool(data["is_realized"])
    movement.realized_at = datetime.utcnow() if movement.is_realized else None
    db.session.commit()
    return jsonify({"movement": movement.to_dict()})


@bp.delete("/<int:movement_id>")
@login_required
def delete_movement(movement_id: int):
    movement = db.session.get(Movement, movement_id)
    if not movement:
        return jsonify({"error": "Movimentação não encontrada."}), 404
    db.session.delete(movement)
    db.session.commit()
    return jsonify({"ok": True})
