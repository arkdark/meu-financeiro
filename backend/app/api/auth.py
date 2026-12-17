from __future__ import annotations

from flask import Blueprint, request, jsonify
from flask_login import login_user, logout_user, current_user, login_required

from ..extensions import db
from ..models import User

bp = Blueprint("auth", __name__)


@bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    if not username or not password:
        return jsonify({"error": "Informe usuário e senha."}), 400

    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        return jsonify({"error": "Usuário ou senha inválidos."}), 401
    if not user.active:
        return jsonify({"error": "Usuário inativo."}), 403

    login_user(user, remember=True)
    return jsonify({"user": user.to_dict(include_preferences=True)})


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    return jsonify({"ok": True})


@bp.get("/me")
def me():
    if not current_user.is_authenticated:
        return jsonify({"authenticated": False}), 200
    return jsonify({"authenticated": True, "user": current_user.to_dict(include_preferences=True)})


@bp.post("/change-password")
@login_required
def change_password():
    data = request.get_json(silent=True) or {}
    current_password = data.get("current_password") or ""
    new_password = data.get("new_password") or ""
    if not current_password or not new_password:
        return jsonify({"error": "Informe a senha atual e a nova senha."}), 400
    if len(new_password) < 6:
        return jsonify({"error": "A nova senha deve ter pelo menos 6 caracteres."}), 400
    if not current_user.check_password(current_password):
        return jsonify({"error": "Senha atual incorreta."}), 400
    current_user.set_password(new_password)
    db.session.commit()
    return jsonify({"ok": True})
