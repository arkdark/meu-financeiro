from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from .ai_tools import (
    TOOLS,
    WRITE_TOOL_NAMES,
    describe_write_action,
    execute_tool,
    prepare_write_action,
)

_PROMPT_DIR = Path(__file__).resolve().parent.parent / "ai" / "prompts"

PROVIDERS: dict[str, dict[str, Any]] = {
    "nvidia": {
        "name": "NVIDIA NIM",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "models": [
            "meta/llama-3.3-70b-instruct",
            "deepseek-ai/deepseek-r1",
            "nvidia/llama-3.3-nemotron-super-49b-v1",
            "qwen/qwen2.5-72b-instruct",
            "mistralai/mistral-large-2-instruct",
            "meta/llama-3.1-8b-instruct",
        ],
    },
    "openrouter": {
        "name": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "models": [
            "openai/gpt-4o-mini",
            "openai/gpt-4.1-mini",
            "anthropic/claude-3.5-haiku",
            "google/gemini-2.0-flash-001",
            "meta-llama/llama-3.3-70b-instruct",
            "deepseek/deepseek-chat",
            "qwen/qwen-2.5-72b-instruct",
        ],
    },
}

PERSONALITIES: dict[str, dict[str, str]] = {
    "advisor": {
        "name": "Consultor financeiro",
        "description": "Sugere melhorias e o que fazer com base nos seus dados.",
        "file": "advisor.md",
    },
    "analyst": {
        "name": "Analista de dados",
        "description": "Comparações, percentuais e tendências do período.",
        "file": "analyst.md",
    },
    "guide": {
        "name": "Guia do sistema",
        "description": "Explica como usar cada tela e recurso do app.",
        "file": "guide.md",
    },
}


class AiProviderError(Exception):
    pass


_MODEL_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}
_MODEL_CACHE_TTL = 300  # segundos


def _provider_headers(provider: str, api_key: str) -> dict[str, str]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    if provider == "openrouter":
        headers["HTTP-Referer"] = os.getenv("OPENROUTER_SITE_URL", "http://localhost")
        headers["X-Title"] = "Meu Financeiro"
    return headers


def _http_error_detail(exc: urllib.error.HTTPError) -> str:
    detail = exc.read().decode("utf-8", errors="replace")
    try:
        parsed = json.loads(detail)
        err = parsed.get("error")
        if isinstance(err, dict):
            detail = str(err.get("message") or detail)
        elif isinstance(err, str):
            detail = err
        elif parsed.get("detail"):
            detail = str(parsed.get("detail"))
    except Exception:
        pass
    return detail[:300]


def fetch_provider_models(provider: str, api_key: str) -> list[dict[str, str]]:
    """Busca a lista de modelos disponíveis no provedor (cache de 5 min)."""
    config = PROVIDERS.get(provider)
    if not config:
        raise AiProviderError("Provedor inválido.")

    now = time.time()
    cached = _MODEL_CACHE.get(provider)
    if cached and now - cached[0] < _MODEL_CACHE_TTL:
        return cached[1]

    url = config["base_url"].rstrip("/") + "/models"
    request = urllib.request.Request(url, headers=_provider_headers(provider, api_key), method="GET")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise AiProviderError(f"Erro ao buscar modelos ({exc.code}): {_http_error_detail(exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        raise AiProviderError(f"Falha ao buscar modelos no provedor: {exc}") from exc

    try:
        data = json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        raise AiProviderError("Resposta inválida ao listar modelos.") from exc

    items = data.get("data") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise AiProviderError("Resposta inválida ao listar modelos.")

    models: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        model_id = item.get("id") or item.get("name")
        if not model_id:
            continue
        model_id = str(model_id)
        if model_id in seen:
            continue
        seen.add(model_id)
        models.append({"id": model_id, "name": str(item.get("name") or model_id)})

    models.sort(key=lambda model: model["id"].lower())
    _MODEL_CACHE[provider] = (now, models)
    return models


def _read_prompt(filename: str) -> str:
    path = _PROMPT_DIR / filename
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def get_api_key(settings) -> str:
    key = settings.nvidia_api_key if settings.provider == "nvidia" else settings.openrouter_api_key
    return (key or "").strip()


def build_system_prompt(settings, *, user_name: str) -> str:
    """Combina as três personalidades sempre ativas + especialista em lançamentos."""
    base = _read_prompt("base.md")
    entries = _read_prompt("entries.md")
    advisor = _read_prompt("advisor.md")
    analyst = _read_prompt("analyst.md")
    guide = _read_prompt("guide.md")
    try:
        from zoneinfo import ZoneInfo

        now = datetime.now(ZoneInfo("America/Sao_Paulo"))
    except Exception:
        now = datetime.now()
    context = (
        "\n\n## Contexto da sessão\n"
        f"- Data atual: {now.strftime('%d/%m/%Y')} ({now.strftime('%Y-%m-%d')})\n"
        f"- Usuário logado: {user_name}\n"
        "- Modo: especialista único com as três personalidades ativas "
        "(lançamentos + consultor financeiro/analista + guia do sistema)\n"
    )
    return "\n\n".join(part for part in [base, entries, advisor, analyst, guide] if part) + context


def call_provider(
    *,
    provider: str,
    model: str,
    api_key: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    config = PROVIDERS.get(provider)
    if not config:
        raise AiProviderError("Provedor inválido.")
    url = config["base_url"].rstrip("/") + "/chat/completions"
    payload: dict[str, Any] = {"model": model, "messages": messages, "temperature": 0.4}
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    headers = _provider_headers(provider, api_key)
    headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise AiProviderError(f"Erro do provedor ({exc.code}): {_http_error_detail(exc)}") from exc
    except Exception as exc:  # noqa: BLE001
        raise AiProviderError(f"Falha ao conectar ao provedor: {exc}") from exc

    try:
        data = json.loads(raw)
        message = data["choices"][0]["message"]
    except Exception as exc:  # noqa: BLE001
        raise AiProviderError("Resposta inválida do provedor.") from exc
    if not isinstance(message, dict):
        raise AiProviderError("Resposta inválida do provedor.")
    return message


def run_assistant_reply(
    *,
    settings,
    user_id: int,
    user_name: str,
    history: list[dict[str, str]],
    user_text: str,
) -> tuple[str, list[dict[str, Any]]]:
    """Retorna (texto_da_resposta, ações_de_escrita_pendentes_de_confirmação)."""
    provider = (settings.provider or "").strip()
    model = (settings.model or "").strip()
    api_key = get_api_key(settings)
    if provider not in PROVIDERS:
        raise AiProviderError("Provedor configurado é inválido. Peça ao administrador para reconfigurar o chat.")
    if not api_key:
        raise AiProviderError("Nenhuma API key configurada para o provedor atual.")
    if not model:
        raise AiProviderError("Nenhum modelo configurado.")

    system = build_system_prompt(settings, user_name=user_name)
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for item in history[-24:]:
        role = item.get("role")
        content = item.get("content") or ""
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_text})

    use_tools = True
    pending_actions: list[dict[str, Any]] = []
    for _ in range(6):
        try:
            reply = call_provider(
                provider=provider,
                model=model,
                api_key=api_key,
                messages=messages,
                tools=TOOLS if use_tools else None,
            )
        except AiProviderError as exc:
            text = str(exc).lower()
            if use_tools and any(token in text for token in ("tool", "function", "400", "422")):
                use_tools = False
                reply = call_provider(
                    provider=provider, model=model, api_key=api_key, messages=messages, tools=None
                )
            else:
                raise

        tool_calls = reply.get("tool_calls") if use_tools else None
        if tool_calls:
            messages.append(
                {"role": "assistant", "content": reply.get("content") or "", "tool_calls": tool_calls}
            )
            for call in tool_calls:
                function = call.get("function") or {}
                name = function.get("name") or ""
                raw_args = function.get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                except Exception:
                    args = {}
                if not isinstance(args, dict):
                    args = {}

                if name in WRITE_TOOL_NAMES:
                    # Ações de escrita NÃO são executadas aqui: viram propostas aguardando confirmação.
                    try:
                        prepared = prepare_write_action(name, args, user_id)
                    except ValueError as exc:
                        result: Any = {"error": str(exc)}
                    except Exception as exc:  # noqa: BLE001
                        result = {"error": f"Erro ao validar a ação: {exc}"}
                    else:
                        summary = describe_write_action(name, prepared)
                        pending_actions.append(
                            {"tool_name": name, "arguments": args, "summary": summary}
                        )
                        result = {
                            "status": "pending_user_confirmation",
                            "message": (
                                "Ação apenas proposta; ela ainda NÃO foi executada. O usuário precisa confirmar "
                                "na tela; depois o sistema executa automaticamente. Informe ao usuário e peça "
                                "que confirme na tela."
                            ),
                            "action": {"tool": name, "summary": summary},
                        }
                else:
                    result = execute_tool(name, args, user_id=user_id)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id") or name,
                        "content": json.dumps(result, ensure_ascii=False, default=str),
                    }
                )
            continue

        content = (reply.get("content") or "").strip()
        if content:
            return content, pending_actions
        return (
            "Não consegui montar uma resposta agora. Tente reformular a pergunta ou trocar o modelo.",
            pending_actions,
        )

    return (
        "A consulta ficou complexa demais para este modelo. Tente dividir a pergunta em partes menores.",
        pending_actions,
    )
