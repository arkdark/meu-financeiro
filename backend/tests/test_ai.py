from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal

from app.extensions import db
from app.models import AiAction, AiConversation, AiMessage, AiSettings, CaixaAccount, Movement, User
from app.services.ai_tools import execute_tool


def test_ai_endpoints_require_login(client):
    assert client.get("/api/ai/options").status_code == 401
    assert client.get("/api/ai/settings").status_code == 401
    assert client.get("/api/ai/conversations").status_code == 401
    assert client.post("/api/ai/conversations").status_code == 401


def test_ai_options_and_non_admin_permissions(client, logged_user):
    options = client.get("/api/ai/options")
    assert options.status_code == 200
    data = options.get_json()
    assert {p["id"] for p in data["providers"]} == {"nvidia", "openrouter"}
    assert {p["id"] for p in data["personalities"]} >= {"advisor", "analyst", "guide"}

    settings = client.get("/api/ai/settings")
    assert settings.status_code == 200
    payload = settings.get_json()["settings"]
    assert payload["provider"] in {"nvidia", "openrouter"}
    assert payload["model"]
    assert payload["can_edit"] is False
    assert "api_key" not in payload

    resp = client.put("/api/ai/settings", json={"provider": "openrouter"})
    assert resp.status_code == 403


def test_ai_models_endpoint(client, app, logged_admin, monkeypatch):
    # Sem API key configurada
    assert client.get("/api/ai/models?provider=nvidia").status_code == 400
    assert client.get("/api/ai/models?provider=invalido").status_code == 400

    client.put(
        "/api/ai/settings",
        json={"provider": "nvidia", "model": "meta/llama-3.3-70b-instruct", "api_key": "nvapi-test"},
    )

    captured = {}

    def fake_models(provider, api_key):
        captured["provider"] = provider
        captured["api_key"] = api_key
        return [{"id": "modelo-a", "name": "Modelo A"}, {"id": "modelo-b", "name": "Modelo B"}]

    monkeypatch.setattr("app.api.ai.fetch_provider_models", fake_models)

    resp = client.get("/api/ai/models?provider=nvidia")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["provider"] == "nvidia"
    assert [model["id"] for model in data["models"]] == ["modelo-a", "modelo-b"]
    assert captured == {"provider": "nvidia", "api_key": "nvapi-test"}


def test_ai_settings_admin_updates_global(client, app, logged_admin, normal_user):
    resp = client.put(
        "/api/ai/settings",
        json={
            "provider": "openrouter",
            "model": "openai/gpt-4o-mini",
            "personality": "analyst",
            "api_key": "sk-test-secret-value",
        },
    )
    assert resp.status_code == 200
    settings = resp.get_json()["settings"]
    assert settings["provider"] == "openrouter"
    assert settings["model"] == "openai/gpt-4o-mini"
    assert settings["personality"] == "analyst"
    assert settings["has_openrouter_key"] is True
    assert settings["can_edit"] is True
    assert "sk-test-secret-value" not in resp.get_data(as_text=True)

    with app.app_context():
        assert AiSettings.query.count() == 1
        stored = AiSettings.query.first()
        assert stored.openrouter_api_key == "sk-test-secret-value"

    # Outro usuário enxerga a mesma configuração global, mas não pode editar.
    login = client.post("/api/auth/login", json={"username": "maria", "password": "secret123"})
    assert login.status_code == 200
    other_settings = client.get("/api/ai/settings").get_json()["settings"]
    assert other_settings["provider"] == "openrouter"
    assert other_settings["model"] == "openai/gpt-4o-mini"
    assert other_settings["has_openrouter_key"] is True
    assert other_settings["can_edit"] is False
    assert client.put("/api/ai/settings", json={"model": "x"}).status_code == 403

    # Validações (de volta como admin)
    client.post("/api/auth/login", json={"username": "admin", "password": "secret123"})
    assert client.put("/api/ai/settings", json={"provider": "invalido"}).status_code == 400
    assert client.put("/api/ai/settings", json={"personality": "invalida"}).status_code == 400
    assert client.put("/api/ai/settings", json={"model": "   "}).status_code == 400


def test_ai_conversations_crud_and_isolation(client, app, logged_user, normal_user, admin_user):
    created = client.post("/api/ai/conversations", json={})
    assert created.status_code == 201
    conv_id = created.get_json()["conversation"]["id"]

    listing = client.get("/api/ai/conversations")
    assert listing.status_code == 200
    assert any(item["id"] == conv_id for item in listing.get_json()["items"])

    detail = client.get(f"/api/ai/conversations/{conv_id}")
    assert detail.status_code == 200
    assert detail.get_json()["conversation"]["messages"] == []

    # Admin não acessa conversa de outro usuário
    client.post("/api/auth/login", json={"username": "admin", "password": "secret123"})
    assert client.get(f"/api/ai/conversations/{conv_id}").status_code == 404
    assert client.delete(f"/api/ai/conversations/{conv_id}").status_code == 404

    # Dono remove a própria conversa
    client.post("/api/auth/login", json={"username": "maria", "password": "secret123"})
    deleted = client.delete(f"/api/ai/conversations/{conv_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/ai/conversations/{conv_id}").status_code == 404


def test_ai_send_message_without_api_key(client, logged_user):
    created = client.post("/api/ai/conversations", json={})
    conv_id = created.get_json()["conversation"]["id"]
    resp = client.post(f"/api/ai/conversations/{conv_id}/messages", json={"content": "Olá"})
    assert resp.status_code == 400
    assert "API key" in resp.get_json()["error"]


def test_ai_send_message_mocked(client, app, logged_user, monkeypatch):
    with app.app_context():
        settings = AiSettings(provider="nvidia", model="meta/llama-3.3-70b-instruct", personality="advisor", nvidia_api_key="test-key")
        db.session.add(settings)
        db.session.commit()

    calls = []

    def fake_reply(**kwargs):
        calls.append(kwargs)
        return "Olá! Seu saldo está positivo.", []

    monkeypatch.setattr("app.api.ai.run_assistant_reply", fake_reply)

    created = client.post("/api/ai/conversations", json={})
    conv_id = created.get_json()["conversation"]["id"]

    assert client.post(f"/api/ai/conversations/{conv_id}/messages", json={"content": "   "}).status_code == 400

    resp = client.post(f"/api/ai/conversations/{conv_id}/messages", json={"content": "Qual o meu saldo?"})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["assistant_message"]["content"] == "Olá! Seu saldo está positivo."
    assert payload["user_message"]["role"] == "user"
    assert payload["conversation"]["title"] == "Qual o meu saldo?"
    assert len(calls) == 1
    assert calls[0]["user_text"] == "Qual o meu saldo?"
    assert calls[0]["history"] == []

    detail = client.get(f"/api/ai/conversations/{conv_id}").get_json()["conversation"]
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]

    with app.app_context():
        assert AiMessage.query.count() == 2
        assert AiConversation.query.first().title == "Qual o meu saldo?"


def test_ai_write_action_requires_confirmation(client, app, logged_user, normal_user, monkeypatch):
    with app.app_context():
        settings = AiSettings(
            provider="nvidia", model="meta/llama-3.3-70b-instruct", personality="advisor", nvidia_api_key="test-key"
        )
        account = CaixaAccount(name="Mercado", kind="despesa", expense_type="variavel", active=True)
        db.session.add_all([settings, account])
        db.session.commit()
        account_id = account.id

    created = client.post("/api/ai/conversations", json={})
    conv_id = created.get_json()["conversation"]["id"]

    calls = {"count": 0}

    def fake_call_provider(*, provider, model, api_key, messages, tools=None):
        calls["count"] += 1
        if calls["count"] == 1:
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "create_movement",
                            "arguments": json.dumps(
                                {
                                    "description": "Conta de luz",
                                    "amount": 150.5,
                                    "caixa_account_id": account_id,
                                    "movement_date": "2026-12-10",
                                    "due_date": "2026-12-15",
                                }
                            ),
                        },
                    }
                ],
            }
        return {"role": "assistant", "content": "Proponho criar essa movimentação. Confirme na tela, por favor."}

    monkeypatch.setattr("app.services.ai_chat.call_provider", fake_call_provider)

    resp = client.post(
        f"/api/ai/conversations/{conv_id}/messages",
        json={"content": "Cria a conta de luz de 150,50 vencendo 15/12"},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["assistant_message"]["content"].startswith("Proponho")
    assert len(payload["actions"]) == 1
    action = payload["actions"][0]
    assert action["status"] == "pending"
    assert action["tool_name"] == "create_movement"
    assert "Conta de luz" in action["summary"]
    action_id = action["id"]

    # Ainda NÃO executou nada
    with app.app_context():
        assert Movement.query.count() == 0

    resolved = client.post(f"/api/ai/actions/{action_id}/resolve", json={"decision": "approve"})
    assert resolved.status_code == 200
    resolved_action = resolved.get_json()["action"]
    assert resolved_action["status"] == "approved"
    assert resolved_action["result"]["message"]

    with app.app_context():
        assert Movement.query.count() == 1
        movement = Movement.query.first()
        assert movement.description == "Conta de luz"
        assert float(movement.amount) == 150.5
        assert movement.due_date == date(2026, 12, 15)

    # Não pode processar duas vezes
    assert client.post(f"/api/ai/actions/{action_id}/resolve", json={"decision": "approve"}).status_code == 409

    detail = client.get(f"/api/ai/conversations/{conv_id}").get_json()["conversation"]
    assert len(detail["actions"]) == 1
    assert detail["actions"][0]["status"] == "approved"


def test_ai_action_reject_isolation_and_failure(client, app, logged_user, normal_user, admin_user):
    with app.app_context():
        conv = AiConversation(user_id=normal_user, title="Ação teste")
        db.session.add(conv)
        db.session.commit()
        action = AiAction(
            conversation_id=conv.id,
            tool_name="delete_movement",
            arguments={"movement_id": 999},
            summary="Excluir movimentação #999",
            status="pending",
        )
        db.session.add(action)
        db.session.commit()
        action_id = action.id

    # Outro usuário (admin) não pode resolver ação de Maria
    client.post("/api/auth/login", json={"username": "admin", "password": "secret123"})
    assert client.post(f"/api/ai/actions/{action_id}/resolve", json={"decision": "approve"}).status_code == 404

    # Dono rejeita
    client.post("/api/auth/login", json={"username": "maria", "password": "secret123"})
    rejected = client.post(f"/api/ai/actions/{action_id}/resolve", json={"decision": "reject"})
    assert rejected.status_code == 200
    assert rejected.get_json()["action"]["status"] == "rejected"

    # Aprovar ação inválida vira status failed
    with app.app_context():
        conv2 = AiConversation(user_id=normal_user, title="Ação inválida")
        db.session.add(conv2)
        db.session.commit()
        action2 = AiAction(
            conversation_id=conv2.id,
            tool_name="delete_movement",
            arguments={"movement_id": 99999},
            summary="Excluir movimentação #99999",
            status="pending",
        )
        db.session.add(action2)
        db.session.commit()
        action2_id = action2.id

    failed = client.post(f"/api/ai/actions/{action2_id}/resolve", json={"decision": "approve"})
    assert failed.status_code == 200
    data = failed.get_json()["action"]
    assert data["status"] == "failed"
    assert data["error"]


def test_ai_write_tool_validation_admin(app, admin_user):
    with app.app_context():
        result = execute_tool(
            "create_caixa_account",
            {"name": "Lazer", "kind": "despesa", "expense_type": "variavel"},
            user_id=admin_user,
        )
        assert result["account"]["name"] == "Lazer"
        duplicate = execute_tool(
            "create_caixa_account",
            {"name": "Lazer", "kind": "despesa", "expense_type": "variavel"},
            user_id=admin_user,
        )
        assert "error" in duplicate
        invalid_movement = execute_tool(
            "create_movement",
            {
                "description": "X",
                "amount": 10,
                "caixa_account_id": 9999,
                "movement_date": "2026-12-01",
                "due_date": "2026-12-02",
            },
            user_id=admin_user,
        )
        assert "error" in invalid_movement


def test_ai_tools_query_system_and_movements(app, admin_user):
    with app.app_context():
        admin_id = admin_user
        other = User(name="Maria", username="maria2", is_admin=False, active=True)
        other.set_password("secret123")
        db.session.add(other)
        db.session.commit()

        receita = CaixaAccount(name="Salário", kind="receita", expense_type=None)
        despesa = CaixaAccount(name="Mercado", kind="despesa", expense_type="variavel")
        db.session.add_all([receita, despesa])
        db.session.commit()
        db.session.add_all(
            [
                Movement(
                    caixa_account_id=receita.id,
                    user_id=admin_id,
                    description="Salário",
                    amount=Decimal("5000.00"),
                    movement_date=date(2026, 12, 5),
                    due_date=date(2026, 12, 5),
                    is_realized=True,
                    realized_at=datetime(2026, 12, 5, 9, 0),
                ),
                Movement(
                    caixa_account_id=despesa.id,
                    user_id=admin_id,
                    description="Feira",
                    amount=Decimal("300.00"),
                    movement_date=date(2026, 12, 8),
                    due_date=date(2026, 12, 10),
                    is_realized=False,
                ),
                Movement(
                    caixa_account_id=despesa.id,
                    user_id=other.id,
                    description="Feira da Maria",
                    amount=Decimal("100.00"),
                    movement_date=date(2026, 12, 9),
                    due_date=date(2026, 12, 11),
                    is_realized=True,
                    realized_at=datetime(2026, 12, 9, 12, 0),
                ),
            ]
        )
        db.session.commit()

        overview = execute_tool("get_system_overview", {}, user_id=admin_id)
        assert overview["app"] == "Meu Financeiro"

        accounts = execute_tool("list_caixa_accounts", {}, user_id=admin_id)
        assert accounts["count"] == 2

        users = execute_tool("list_users", {}, user_id=admin_id)
        assert users["count"] == 2

        individual = execute_tool(
            "query_movements",
            {"start_date": "2026-12-01", "end_date": "2026-12-31", "scope": "individual", "date_basis": "due_date"},
            user_id=admin_id,
        )
        assert individual["total_count"] == 2
        assert individual["totals"]["receitas"] == 5000.0
        assert individual["totals"]["despesas"] == 300.0
        assert individual["totals"]["saldo"] == 4700.0

        general = execute_tool(
            "query_movements",
            {"start_date": "2026-12-01", "end_date": "2026-12-31", "scope": "general", "status": "settled"},
            user_id=admin_id,
        )
        assert general["total_count"] == 2
        assert general["totals"]["despesas"] == 100.0

        by_payment = execute_tool(
            "query_movements",
            {"start_date": "2026-12-01", "end_date": "2026-12-31", "date_basis": "payment_date"},
            user_id=admin_id,
        )
        assert by_payment["total_count"] == 2

        dashboard = execute_tool(
            "get_dashboard_summary", {"month": "2026-12", "scope": "individual"}, user_id=admin_id
        )
        assert dashboard["month"] == "2026-12"
        assert dashboard["cards"]["wallet_balance"] == 5000.0  # só despesas realizadas entram no saldo
        assert dashboard["cards"]["expenses_open"] == 300.0

        categories = execute_tool(
            "get_category_totals",
            {"start_date": "2026-12-01", "end_date": "2026-12-31", "scope": "general"},
            user_id=admin_id,
        )
        assert categories["count"] == 3
        assert categories["accounts"][0]["total"] == 5000.0
