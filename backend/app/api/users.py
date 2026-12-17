from __future__ import annotations

from functools import wraps

from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user

from ..extensions import db
from ..models import User, default_preferences

bp = Blueprint("users", __name__)


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if not current_user.is_admin:
            return jsonify({"error": "Acesso restrito a administradores."}), 403
        return fn(*args, **kwargs)

    return wrapper


@bp.get("")
@admin_required
def list_users():
    users = User.query.order_by(User.name.asc()).all()
    return jsonify({"items": [u.to_dict() for u in users]})


@bp.post("")
@admin_required
def create_user():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    is_admin = bool(data.get("is_admin", False))
    active = bool(data.get("active", True))

    if not name or not username or not password:
        return jsonify({"error": "Nome, usuário e senha são obrigatórios."}), 400
    if len(password) < 6:
        return jsonify({"error": "A senha deve ter pelo menos 6 caracteres."}), 400
    if User.query.filter_by(username=username).first():
        return jsonify({"error": "Já existe um usuário com esse login."}), 409

    user = User(name=name, username=username, is_admin=is_admin, active=active, preferences=default_preferences())
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return jsonify({"user": user.to_dict()}), 201


@bp.put("/<int:user_id>")
@admin_required
def update_user(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"error": "Usuário não encontrado."}), 404
    data = request.get_json(silent=True) or {}

    if "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            return jsonify({"error": "Nome é obrigatório."}), 400
        user.name = name
    if "username" in data:
        username = (data.get("username") or "").strip()
        if not username:
            return jsonify({"error": "Usuário é obrigatório."}), 400
        existing = User.query.filter(User.username == username, User.id != user.id).first()
        if existing:
            return jsonify({"error": "Já existe um usuário com esse login."}), 409
        user.username = username
    if "is_admin" in data:
        user.is_admin = bool(data["is_admin"])
    if "active" in data:
        new_active = bool(data["active"])
        if user.id == current_user.id and not new_active:
            return jsonify({"error": "Você não pode desativar o próprio usuário."}), 400
        user.active = new_active
    if "password" in data and data["password"]:
        password = data["password"]
        if len(password) < 6:
            return jsonify({"error": "A senha deve ter pelo menos 6 caracteres."}), 400
        user.set_password(password)

    # Prevent removing last admin
    if not user.is_admin or not user.active:
        admins = User.query.filter_by(is_admin=True, active=True).count()
        # if this user was an active admin before change, the count may already reflect; safe check:
        if admins == 0:
            db.session.rollback()
            return jsonify({"error": "Deve existir ao menos um administrador ativo."}), 400

    db.session.commit()
    return jsonify({"user": user.to_dict()})


@bp.delete("/<int:user_id>")
@admin_required
def delete_user(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"error": "Usuário não encontrado."}), 404
    if user.id == current_user.id:
        return jsonify({"error": "Você não pode excluir o próprio usuário."}), 409
    if user.movements:
        return jsonify({"error": "Usuário possui movimentações. Desative-o em vez de excluir."}), 409
    # also block if created movements
    from ..models import Movement
    created = Movement.query.filter_by(created_by_id=user.id).count()
    if created:
        return jsonify({"error": "Usuário possui movimentações vinculadas. Desative-o em vez de excluir."}), 409

    db.session.delete(user)
    db.session.commit()
    return jsonify({"ok": True})
