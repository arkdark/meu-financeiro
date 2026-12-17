from __future__ import annotations


def test_admin_can_create_user(client, logged_admin):
    resp = client.post("/api/users", json={
        "name": "João",
        "username": "joao",
        "password": "secret123",
        "is_admin": False,
        "active": True,
    })
    assert resp.status_code == 201
    assert resp.get_json()["user"]["username"] == "joao"


def test_non_admin_cannot_create_user(client, logged_user):
    resp = client.post("/api/users", json={
        "name": "X",
        "username": "x",
        "password": "secret123",
    })
    assert resp.status_code == 403


def test_cannot_delete_self(client, logged_admin, admin_user):
    resp = client.delete(f"/api/users/{admin_user}")
    assert resp.status_code == 409


def test_cannot_delete_user_with_movements(client, app, logged_admin, normal_user, sample_accounts):
    # create movement for normal_user
    client.post("/api/movements", json={
        "caixa_account_id": sample_accounts["despesa"],
        "user_id": normal_user,
        "description": "Conta luz",
        "amount": 100.50,
        "movement_date": "2026-12-01",
        "due_date": "2026-12-10",
        "is_realized": False,
    })
    resp = client.delete(f"/api/users/{normal_user}")
    assert resp.status_code == 409
