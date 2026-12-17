from __future__ import annotations

from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user

from ..extensions import db
from ..models import default_preferences

bp = Blueprint("preferences", __name__)

ALLOWED_WIDGETS = {"cards", "expense_bars", "expense_ranking"}
ALLOWED_SECTIONS = {"individual", "general"}


def _normalize_layout(layout: dict) -> dict:
    base = default_preferences()["dashboard"]
    result = {}
    for section in ALLOWED_SECTIONS:
        items = layout.get(section) if isinstance(layout, dict) else None
        if not isinstance(items, list):
            result[section] = base[section]
            continue
        seen = set()
        cleaned = []
        for item in items:
            if not isinstance(item, dict):
                continue
            wid = item.get("id")
            if wid not in ALLOWED_WIDGETS or wid in seen:
                continue
            seen.add(wid)
            cleaned.append({"id": wid, "visible": bool(item.get("visible", True))})
        # append any missing widgets as visible at end
        for wid in ["cards", "expense_bars", "expense_ranking"]:
            if wid not in seen:
                cleaned.append({"id": wid, "visible": True})
        result[section] = cleaned
    return result


@bp.get("/me/preferences")
@login_required
def get_preferences():
    prefs = current_user.preferences or default_preferences()
    dashboard = _normalize_layout((prefs or {}).get("dashboard", {}))
    return jsonify({"preferences": {"dashboard": dashboard}})


@bp.put("/me/preferences")
@login_required
def put_preferences():
    data = request.get_json(silent=True) or {}
    prefs = data.get("preferences")
    if not isinstance(prefs, dict):
        return jsonify({"error": "Payload inválido."}), 400
    dashboard = prefs.get("dashboard")
    if not isinstance(dashboard, dict):
        return jsonify({"error": "Dashboard inválido."}), 400
    normalized = _normalize_layout(dashboard)
    current = current_user.preferences or default_preferences()
    current["dashboard"] = normalized
    current_user.preferences = current
    db.session.commit()
    return jsonify({"preferences": {"dashboard": normalized}})
