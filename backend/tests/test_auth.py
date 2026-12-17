from __future__ import annotations

from app.extensions import db
from app.models import User


def test_login_success(client, admin_user):
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "secret123"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["user"]["username"] == "admin"
    assert data["user"]["is_admin"] is True


def test_login_invalid(client, admin_user):
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert resp.status_code == 401


def test_login_inactive(client, app):
    with app.app_context():
        user = User(name="Off", username="off", is_admin=False, active=False)
        user.set_password("secret123")
        db.session.add(user)
        db.session.commit()
    resp = client.post("/api/auth/login", json={"username": "off", "password": "secret123"})
    assert resp.status_code == 403


def test_me_authenticated(client, logged_admin):
    resp = client.get("/api/auth/me")
    data = resp.get_json()
    assert data["authenticated"] is True
    assert data["user"]["username"] == "admin"


def test_logout(client, logged_admin):
    resp = client.post("/api/auth/logout")
    assert resp.status_code == 200
    resp = client.get("/api/auth/me")
    assert resp.get_json()["authenticated"] is False
