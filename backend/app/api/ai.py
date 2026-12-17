from __future__ import annotations

from datetime import datetime

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from ..extensions import db
from ..models import AiAction, AiConversation, AiMessage, AiSettings
from ..services.ai_tools import execute_tool
from ..services.ai_chat import (
    PERSONALITIES,
    PROVIDERS,
    AiProviderError,
    fetch_provider_models,
    get_api_key,
    run_assistant_reply,
)

bp = Blueprint("ai", __name__)


def _get_settings() -> AiSettings:
    settings = AiSettings.query.order_by(AiSettings.id.asc()).first()
    if not settings:
        settings = AiSettings(
            provider="nvidia",
            model=PROVIDERS["nvidia"]["models"][0],
            personality="advisor",
        )
        db.session.add(settings)
        db.session.commit()
        return settings
    if not settings.model:
        settings.model = PROVIDERS.get(settings.provider, PROVIDERS["nvidia"])["models"][0]
        db.session.commit()
    return settings


def _serialize_settings(settings: AiSettings) -> dict:
    return {
        "provider": settings.provider,
        "model": settings.model,
        "personality": settings.personality,
        "has_nvidia_key": bool((settings.nvidia_api_key or "").strip()),
        "has_openrouter_key": bool((settings.openrouter_api_key or "").strip()),
        "can_edit": bool(current_user.is_admin),
    }


def _owned_conversation(conv_id: int) -> AiConversation | None:
    conversation = db.session.get(AiConversation, conv_id)
    if not conversation or conversation.user_id != current_user.id:
        return None
    return conversation


def _serialize_action(action: AiAction) -> dict:
    return action.to_dict()


@bp.get("/options")
@login_required
def options():
    return jsonify(
        {
            "providers": [
                {
                    "id": provider_id,
                    "name": config["name"],
                    "base_url": config["base_url"],
                    "models": config["models"],
                }
                for provider_id, config in PROVIDERS.items()
            ],
            "personalities": [
                {
                    "id": personality_id,
                    "name": config["name"],
                    "description": config["description"],
                }
                for personality_id, config in PERSONALITIES.items()
            ],
        }
    )


@bp.get("/models")
@login_required
def list_models():
    provider = str(request.args.get("provider") or "").strip().lower()
    if provider not in PROVIDERS:
        return jsonify({"error": "Provedor inválido."}), 400

    settings = _get_settings()
    api_key = settings.nvidia_api_key if provider == "nvidia" else settings.openrouter_api_key
    if not (api_key or "").strip():
        return (
            jsonify({"error": f"Configure a API key do {PROVIDERS[provider]['name']} para listar os modelos."}),
            400,
        )

    try:
        models = fetch_provider_models(provider, api_key.strip())
    except AiProviderError as exc:
        return jsonify({"error": str(exc)}), 502

    return jsonify({"provider": provider, "models": models})


@bp.get("/settings")
@login_required
def get_settings():
    return jsonify({"settings": _serialize_settings(_get_settings())})


@bp.put("/settings")
@login_required
def put_settings():
    if not current_user.is_admin:
        return jsonify({"error": "Apenas administradores podem alterar a configuração do chat."}), 403

    data = request.get_json(silent=True) or {}
    settings = _get_settings()

    if "provider" in data:
        provider = str(data.get("provider") or "").strip().lower()
        if provider not in PROVIDERS:
            return jsonify({"error": "Provedor inválido."}), 400
        settings.provider = provider

    if "model" in data:
        model = str(data.get("model") or "").strip()
        if not model:
            return jsonify({"error": "Informe o modelo."}), 400
        if len(model) > 200:
            return jsonify({"error": "Nome do modelo muito longo."}), 400
        settings.model = model

    if "personality" in data:
        personality = str(data.get("personality") or "").strip().lower()
        if personality not in PERSONALITIES:
            return jsonify({"error": "Personalidade inválida."}), 400
        settings.personality = personality

    if "api_key" in data and data.get("api_key"):
        api_key = str(data.get("api_key")).strip()
        if len(api_key) > 500:
            return jsonify({"error": "API key muito longa."}), 400
        if settings.provider == "nvidia":
            settings.nvidia_api_key = api_key
        else:
            settings.openrouter_api_key = api_key

    if not settings.model:
        settings.model = PROVIDERS.get(settings.provider, PROVIDERS["nvidia"])["models"][0]

    settings.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({"settings": _serialize_settings(settings)})


@bp.get("/conversations")
@login_required
def list_conversations():
    conversations = (
        AiConversation.query.filter_by(user_id=current_user.id)
        .order_by(AiConversation.updated_at.desc(), AiConversation.id.desc())
        .all()
    )
    return jsonify({"items": [conversation.to_dict() for conversation in conversations]})


@bp.post("/conversations")
@login_required
def create_conversation():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "Novo chat").strip()[:200] or "Novo chat"
    conversation = AiConversation(user_id=current_user.id, title=title)
    db.session.add(conversation)
    db.session.commit()
    return jsonify({"conversation": conversation.to_dict(include_messages=True)}), 201


@bp.get("/conversations/<int:conv_id>")
@login_required
def get_conversation(conv_id: int):
    conversation = _owned_conversation(conv_id)
    if not conversation:
        return jsonify({"error": "Conversa não encontrada."}), 404
    data = conversation.to_dict(include_messages=True)
    data["actions"] = [_serialize_action(action) for action in conversation.actions]
    return jsonify({"conversation": data})


@bp.delete("/conversations/<int:conv_id>")
@login_required
def delete_conversation(conv_id: int):
    conversation = _owned_conversation(conv_id)
    if not conversation:
        return jsonify({"error": "Conversa não encontrada."}), 404
    db.session.delete(conversation)
    db.session.commit()
    return jsonify({"ok": True})


@bp.post("/conversations/<int:conv_id>/messages")
@login_required
def send_message(conv_id: int):
    conversation = _owned_conversation(conv_id)
    if not conversation:
        return jsonify({"error": "Conversa não encontrada."}), 404

    data = request.get_json(silent=True) or {}
    content = str(data.get("content") or "").strip()
    if not content:
        return jsonify({"error": "Escreva uma mensagem."}), 400
    if len(content) > 8000:
        return jsonify({"error": "Mensagem muito longa (máximo 8000 caracteres)."}), 400

    settings = _get_settings()
    if not get_api_key(settings):
        return (
            jsonify({"error": "Chat não configurado: peça ao administrador para informar a API key do provedor."}),
            400,
        )
    if not (settings.model or "").strip():
        return jsonify({"error": "Nenhum modelo configurado para o chat."}), 400

    history = [
        {"role": message.role, "content": message.content}
        for message in conversation.messages
        if message.role in {"user", "assistant"}
    ]

    try:
        reply_text, pending_actions = run_assistant_reply(
            settings=settings,
            user_id=current_user.id,
            user_name=current_user.name,
            history=history,
            user_text=content,
        )
    except AiProviderError as exc:
        return jsonify({"error": str(exc)}), 502

    user_message = AiMessage(conversation_id=conversation.id, role="user", content=content, model=settings.model)
    assistant_message = AiMessage(
        conversation_id=conversation.id, role="assistant", content=reply_text, model=settings.model
    )
    db.session.add_all([user_message, assistant_message])
    db.session.flush()

    actions: list[AiAction] = []
    for proposal in pending_actions:
        action = AiAction(
            conversation_id=conversation.id,
            message_id=assistant_message.id,
            tool_name=str(proposal.get("tool_name") or ""),
            arguments=proposal.get("arguments") or {},
            summary=str(proposal.get("summary") or ""),
            status="pending",
        )
        db.session.add(action)
        actions.append(action)

    if not history and (conversation.title or "").strip() in {"", "Novo chat"}:
        conversation.title = content.replace("\n", " ").strip()[:60] or "Novo chat"
    conversation.updated_at = datetime.utcnow()
    db.session.commit()

    return jsonify(
        {
            "user_message": user_message.to_dict(),
            "assistant_message": assistant_message.to_dict(),
            "conversation": {"id": conversation.id, "title": conversation.title},
            "actions": [_serialize_action(action) for action in actions],
        }
    )


@bp.post("/actions/<int:action_id>/resolve")
@login_required
def resolve_action(action_id: int):
    """Confirma ou cancela uma ação proposta pela IA (permissão do usuário na tela)."""
    action = db.session.get(AiAction, action_id)
    if not action:
        return jsonify({"error": "Ação não encontrada."}), 404
    conversation = db.session.get(AiConversation, action.conversation_id)
    if not conversation or conversation.user_id != current_user.id:
        return jsonify({"error": "Ação não encontrada."}), 404

    data = request.get_json(silent=True) or {}
    decision = str(data.get("decision") or "").strip().lower()
    if decision not in {"approve", "reject"}:
        return jsonify({"error": "decision deve ser 'approve' ou 'reject'."}), 400
    if action.status != "pending":
        return jsonify({"error": "Esta ação já foi processada."}), 409

    if decision == "reject":
        action.status = "rejected"
        action.resolved_at = datetime.utcnow()
        conversation.updated_at = datetime.utcnow()
        db.session.commit()
        return jsonify({"action": _serialize_action(action)})

    result = execute_tool(action.tool_name, action.arguments or {}, user_id=current_user.id)
    action.resolved_at = datetime.utcnow()
    if isinstance(result, dict) and result.get("error"):
        action.status = "failed"
        action.error = str(result.get("error"))
        action.result = None
    else:
        action.status = "approved"
        action.result = result if isinstance(result, dict) else {"message": str(result)}
        action.error = None
    conversation.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({"action": _serialize_action(action)})
