from __future__ import annotations

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import User, CaixaAccount


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def admin_user(app):
    with app.app_context():
        user = User(name="Admin", username="admin", is_admin=True, active=True)
        user.set_password("secret123")
        db.session.add(user)
        db.session.commit()
        return user.id


@pytest.fixture()
def normal_user(app):
    with app.app_context():
        user = User(name="Maria", username="maria", is_admin=False, active=True)
        user.set_password("secret123")
        db.session.add(user)
        db.session.commit()
        return user.id


def login(client, username: str, password: str):
    return client.post("/api/auth/login", json={"username": username, "password": password})


@pytest.fixture()
def logged_admin(client, admin_user):
    resp = login(client, "admin", "secret123")
    assert resp.status_code == 200
    return admin_user


@pytest.fixture()
def logged_user(client, normal_user):
    resp = login(client, "maria", "secret123")
    assert resp.status_code == 200
    return normal_user


@pytest.fixture()
def sample_accounts(app, logged_admin):
    with app.app_context():
        receita = CaixaAccount(name="Salário", kind="receita", expense_type=None, active=True)
        despesa = CaixaAccount(name="Moradia", kind="despesa", expense_type="fixa", active=True)
        db.session.add_all([receita, despesa])
        db.session.commit()
        return {"receita": receita.id, "despesa": despesa.id}
