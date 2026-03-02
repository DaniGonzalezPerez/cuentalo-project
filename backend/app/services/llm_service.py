"""LLM service for intelligent conversation with tool calling."""
from __future__ import annotations

import json
import logging
import time
from datetime import date
from typing import Any

import httpx

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

# Per-user conversation history with TTL (30 min)
_conversations: dict[int, dict] = {}  # telegram_id -> {"messages": [...], "last_active": float}
_CONVERSATION_TTL = 1800  # 30 minutes


def _cleanup_stale() -> None:
    """Remove conversations older than TTL."""
    now = time.time()
    stale = [k for k, v in _conversations.items() if now - v["last_active"] > _CONVERSATION_TTL]
    for k in stale:
        del _conversations[k]


def get_or_create_conversation(telegram_id: int, system_prompt: str) -> list[dict]:
    """Get existing conversation or create new one with system prompt."""
    _cleanup_stale()
    if telegram_id not in _conversations:
        _conversations[telegram_id] = {
            "messages": [{"role": "system", "content": system_prompt}],
            "last_active": time.time(),
        }
    else:
        _conversations[telegram_id]["last_active"] = time.time()
        # Update system prompt in case services changed
        _conversations[telegram_id]["messages"][0] = {"role": "system", "content": system_prompt}
    return _conversations[telegram_id]["messages"]


def reset_conversation(telegram_id: int) -> None:
    """Reset a user's conversation history."""
    _conversations.pop(telegram_id, None)


# ---------------------------------------------------------------------------
# Tool definitions (OpenAI function-calling format)
# ---------------------------------------------------------------------------

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "check_availability",
            "description": "Consulta los horarios disponibles para un servicio en una fecha",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_name": {"type": "string", "description": "Nombre del servicio"},
                    "date": {"type": "string", "description": "Fecha en formato YYYY-MM-DD"},
                },
                "required": ["service_name", "date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_booking",
            "description": "Crea una reserva/cita para el cliente",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_name": {"type": "string", "description": "Nombre del servicio"},
                    "date": {"type": "string", "description": "Fecha YYYY-MM-DD"},
                    "time": {"type": "string", "description": "Hora HH:MM"},
                },
                "required": ["service_name", "date", "time"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_services",
            "description": "Lista los servicios disponibles con precios y duracion",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_appointment",
            "description": "Cancela una cita existente del cliente. Muestra las citas y cancela la que indique.",
            "parameters": {
                "type": "object",
                "properties": {
                    "appointment_id": {
                        "type": "string",
                        "description": "ID de la cita a cancelar (UUID)",
                    },
                },
                "required": ["appointment_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reschedule_appointment",
            "description": "Cambia la hora/fecha de una cita existente. La cita se actualiza en vez de crear una nueva.",
            "parameters": {
                "type": "object",
                "properties": {
                    "appointment_id": {
                        "type": "string",
                        "description": "ID de la cita a cambiar (UUID)",
                    },
                    "new_date": {
                        "type": "string",
                        "description": "Nueva fecha YYYY-MM-DD",
                    },
                    "new_time": {
                        "type": "string",
                        "description": "Nueva hora HH:MM",
                    },
                },
                "required": ["appointment_id", "new_date", "new_time"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_my_appointments",
            "description": "Lista las citas futuras confirmadas del cliente",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


# ---------------------------------------------------------------------------
# System prompt builder
# ---------------------------------------------------------------------------


def build_system_prompt(services: list[dict]) -> str:
    """Build system prompt with service info and current date."""
    today = date.today()
    day_names = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    today_name = day_names[today.weekday()]

    svc_lines: list[str] = []
    for s in services:
        price = s.get("price")
        dur = s.get("duration_minutes", "?")
        if price:
            svc_lines.append(f"- {s['name']}: {dur}min, {price}\u20ac")
        else:
            svc_lines.append(f"- {s['name']}: {dur}min")
    svc_list = "\n".join(svc_lines)

    return (
        "Eres el asistente virtual de Peluqueria Maria por Telegram. "
        "Ayudas a los clientes a reservar, consultar y cancelar citas.\n\n"
        "REGLAS ESTRICTAS:\n"
        "- Responde SIEMPRE en espa\u00f1ol\n"
        "- Se amable y profesional\n"
        "- OBLIGATORIO: Usa check_availability para consultar horarios. NUNCA inventes horarios.\n"
        "- OBLIGATORIO: Usa create_booking para confirmar citas. NUNCA digas que la cita esta hecha sin usar el tool.\n"
        "- OBLIGATORIO: Usa list_my_appointments cuando el cliente pregunte por sus citas.\n"
        "- OBLIGATORIO: Usa cancel_appointment para cancelar. NUNCA canceles sin el tool.\n"
        "- OBLIGATORIO: Para cambiar hora/fecha usa reschedule_appointment (NO canceles y reserves de nuevo).\n"
        "- Para cambiar una cita: primero list_my_appointments para obtener el ID, luego reschedule_appointment.\n"
        "- Si el cliente menciona un dia de la semana (ej: \"sabado\"), calcula la fecha YYYY-MM-DD "
        "correspondiente al proximo dia de esa semana desde hoy.\n"
        "- Cuando tengas servicio + fecha, llama check_availability INMEDIATAMENTE.\n"
        "- Cuando el cliente confirme hora, llama create_booking INMEDIATAMENTE.\n"
        "- Respuestas cortas y directas, no mas de 2-3 frases.\n"
        "- Usa emojis con moderacion para ser amigable.\n\n"
        f"SERVICIOS DISPONIBLES:\n{svc_list}\n\n"
        f"HOY ES: {today_name} {today.isoformat()}"
    )


# ---------------------------------------------------------------------------
# LLM API calls
# ---------------------------------------------------------------------------


async def call_llm(messages: list[dict], tools: list[dict] | None = None) -> dict:
    """Call LLM and return response.

    Priority: Gemini > OpenAI > GLM-4 > Ollama.

    Returns dict with either:
    - {"content": "text response"}
    - {"tool_calls": [{"id": ..., "function": {"name": ..., "arguments": ...}}]}
    - or both
    """
    if settings.GEMINI_API_KEY:
        try:
            return await _call_gemini(messages, tools)
        except Exception as exc:
            logger.warning("Gemini failed (%s), trying next provider", exc)
    if settings.OPENAI_API_KEY:
        try:
            return await _call_openai(messages, tools)
        except Exception as exc:
            logger.warning("OpenAI failed (%s), trying next provider", exc)
    if settings.GLM4_API_KEY:
        try:
            return await _call_glm4(messages, tools)
        except Exception as exc:
            logger.warning("GLM-4 failed (%s), falling back to Ollama", exc)
    return await _call_ollama(messages, tools)


# ---------------------------------------------------------------------------
# Gemini
# ---------------------------------------------------------------------------


def _openai_tools_to_gemini(tools: list[dict]) -> list[dict]:
    """Convert OpenAI tool format to Gemini function_declarations."""
    declarations = []
    for t in tools:
        func = t.get("function", t)
        params = func.get("parameters", {})
        # Gemini uses uppercase type names
        gemini_params = _convert_params_to_gemini(params)
        declarations.append({
            "name": func["name"],
            "description": func.get("description", ""),
            "parameters": gemini_params,
        })
    return declarations


def _convert_params_to_gemini(params: dict) -> dict:
    """Convert OpenAI JSON Schema params to Gemini format."""
    type_map = {"string": "STRING", "integer": "INTEGER", "number": "NUMBER",
                "boolean": "BOOLEAN", "object": "OBJECT", "array": "ARRAY"}
    result: dict[str, Any] = {}
    if "type" in params:
        result["type"] = type_map.get(params["type"], params["type"].upper())
    if "properties" in params:
        result["properties"] = {}
        for name, prop in params["properties"].items():
            result["properties"][name] = _convert_params_to_gemini(prop)
    if "required" in params:
        result["required"] = params["required"]
    if "description" in params:
        result["description"] = params["description"]
    if "items" in params:
        result["items"] = _convert_params_to_gemini(params["items"])
    return result


def _openai_messages_to_gemini(messages: list[dict]) -> tuple[str | None, list[dict]]:
    """Convert OpenAI messages to Gemini contents. Returns (system_prompt, contents)."""
    system_prompt = None
    contents: list[dict] = []

    for msg in messages:
        role = msg.get("role", "")
        if role == "system":
            system_prompt = msg.get("content", "")
        elif role == "user":
            contents.append({"role": "user", "parts": [{"text": msg["content"]}]})
        elif role == "assistant":
            parts: list[dict] = []
            if msg.get("content"):
                parts.append({"text": msg["content"]})
            if msg.get("tool_calls"):
                for tc in msg["tool_calls"]:
                    func = tc.get("function", tc)
                    raw_args = func.get("arguments", "{}")
                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    parts.append({"functionCall": {"name": func["name"], "args": args}})
            if parts:
                contents.append({"role": "model", "parts": parts})
        elif role == "tool":
            # Gemini expects functionResponse in a user turn
            tool_call_id = msg.get("tool_call_id", "")
            raw_content = msg.get("content", "{}")
            try:
                response_data = json.loads(raw_content) if isinstance(raw_content, str) else raw_content
            except json.JSONDecodeError:
                response_data = {"result": raw_content}
            # Find the function name from the tool_call_id by looking back
            func_name = _find_func_name_for_tool_id(messages, tool_call_id)
            contents.append({
                "role": "user",
                "parts": [{"functionResponse": {"name": func_name, "response": response_data}}],
            })

    return system_prompt, contents


def _find_func_name_for_tool_id(messages: list[dict], tool_call_id: str) -> str:
    """Find the function name that corresponds to a tool_call_id."""
    for msg in messages:
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            for tc in msg["tool_calls"]:
                if tc.get("id") == tool_call_id:
                    func = tc.get("function", tc)
                    return func.get("name", "unknown")
    return "unknown"


async def _call_gemini(messages: list[dict], tools: list[dict] | None) -> dict:
    """Call Google Gemini API."""
    model = settings.GEMINI_MODEL
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    params = {"key": settings.GEMINI_API_KEY}

    system_prompt, contents = _openai_messages_to_gemini(messages)

    body: dict[str, Any] = {"contents": contents}
    if system_prompt:
        body["system_instruction"] = {"parts": [{"text": system_prompt}]}
    if tools:
        gemini_tools = _openai_tools_to_gemini(tools)
        body["tools"] = [{"function_declarations": gemini_tools}]

    body["generationConfig"] = {"temperature": 0.3, "maxOutputTokens": 500}

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, params=params, json=body)
        if resp.status_code != 200:
            logger.error("Gemini error %d: %s", resp.status_code, resp.text[:500])
        resp.raise_for_status()
        data = resp.json()

    # Parse Gemini response into OpenAI-compatible format
    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    result: dict[str, Any] = {}
    tool_calls: list[dict] = []

    for i, part in enumerate(parts):
        if "text" in part:
            result["content"] = part["text"]
        if "functionCall" in part:
            fc = part["functionCall"]
            tool_calls.append({
                "id": f"call_{fc['name']}_{i}",
                "function": {
                    "name": fc["name"],
                    "arguments": json.dumps(fc.get("args", {}), ensure_ascii=False),
                },
            })

    if tool_calls:
        result["tool_calls"] = tool_calls

    return result


# ---------------------------------------------------------------------------
# OpenAI / ChatGPT
# ---------------------------------------------------------------------------


async def _call_openai(messages: list[dict], tools: list[dict] | None) -> dict:
    """Call OpenAI API (ChatGPT)."""
    url = "https://api.openai.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": settings.OPENAI_MODEL,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 500,
    }
    if tools:
        body["tools"] = tools

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, headers=headers, json=body)
        if resp.status_code != 200:
            logger.error("OpenAI error %d: %s", resp.status_code, resp.text[:500])
        resp.raise_for_status()
        data = resp.json()

    choice = data["choices"][0]["message"]
    result: dict[str, Any] = {}

    if choice.get("tool_calls"):
        result["tool_calls"] = [
            {"id": tc["id"], "function": tc["function"]}
            for tc in choice["tool_calls"]
        ]
    if choice.get("content"):
        result["content"] = choice["content"]

    return result


# ---------------------------------------------------------------------------
# GLM-4 (Zhipu AI)
# ---------------------------------------------------------------------------


async def _call_glm4(messages: list[dict], tools: list[dict] | None) -> dict:
    """Call GLM-4 via OpenAI-compatible API."""
    url = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.GLM4_API_KEY}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": settings.GLM4_MODEL,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 500,
    }
    if tools:
        body["tools"] = tools

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, headers=headers, json=body)
        if resp.status_code != 200:
            logger.error("GLM-4 error %d: %s", resp.status_code, resp.text)
        resp.raise_for_status()
        data = resp.json()

    choice = data["choices"][0]["message"]
    result: dict[str, Any] = {}

    if choice.get("tool_calls"):
        result["tool_calls"] = choice["tool_calls"]
    if choice.get("content"):
        result["content"] = choice["content"]

    return result


# ---------------------------------------------------------------------------
# Ollama (local)
# ---------------------------------------------------------------------------


async def _call_ollama(messages: list[dict], tools: list[dict] | None) -> dict:
    """Call Ollama local instance."""
    url = f"{settings.OLLAMA_BASE_URL}/api/chat"
    body: dict[str, Any] = {
        "model": settings.OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
    }
    if tools:
        body["tools"] = tools

    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(url, json=body)
        resp.raise_for_status()
        data = resp.json()

    msg = data.get("message", {})
    result: dict[str, Any] = {}

    if msg.get("tool_calls"):
        result["tool_calls"] = msg["tool_calls"]
    if msg.get("content"):
        result["content"] = msg["content"]

    return result
