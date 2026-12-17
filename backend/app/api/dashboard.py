from __future__ import annotations

from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user

from ..services.dashboard import get_dashboard

bp = Blueprint("dashboard", __name__)


@bp.get("")
@login_required
def dashboard():
    month = request.args.get("month")
    try:
        data = get_dashboard(month=month, user_id=current_user.id)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(data)
