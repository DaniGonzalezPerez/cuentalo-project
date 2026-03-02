"""LLM-powered natural language booking handler.

Replaces the old pattern-matching approach with an LLM conversation engine
that uses tool calling (function calling) to interact with the booking system.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime, time, timezone

from telegram import Update
from telegram.ext import ContextTypes

from backend.app.bot.handlers.cancel import get_upcoming_appointments
from backend.app.bot.handlers.booking import get_active_services
from backend.app.bot.handlers.start import get_or_create_client
from backend.app.core.config import settings
from backend.app.core.database import async_session_factory
from backend.app.services.appointment_service import (
    cancel_appointment as cancel_appointment_service,
    create_appointment,
    reschedule_appointment as reschedule_appointment_service,
)
from backend.app.services.availability import get_available_slots
from backend.app.services.llm_service import (
    TOOLS,
    build_system_prompt,
    call_llm,
    get_or_create_conversation,
    reset_conversation,
)

logger = logging.getLogger(__name__)

FALLBACK_MESSAGE = (
    "Lo siento, no puedo procesar tu mensaje ahora. Puedes usar:\n"
    "/reservar - Reservar cita\n"
    "/cancelar - Cancelar cita\n"
    "/miscitas - Ver tus citas"
)

MAX_TOOL_ROUNDS = 5


# ---------------------------------------------------------------------------
# Utility kept from original
# ---------------------------------------------------------------------------


def format_date_spanish(d: date) -> str:
    """Format a date in Spanish, e.g. 'lunes 6 de enero'."""
    days = [
        "lunes",
        "martes",
        "miercoles",
        "jueves",
        "viernes",
        "sabado",
        "domingo",
    ]
    months = [
        "enero",
        "febrero",
        "marzo",
        "abril",
        "mayo",
        "junio",
        "julio",
        "agosto",
        "septiembre",
        "octubre",
        "noviembre",
        "diciembre",
    ]
    return f"{days[d.weekday()]} {d.day} de {months[d.month - 1]}"


# ---------------------------------------------------------------------------
# Tool executors -- these talk to the real DB
# ---------------------------------------------------------------------------


def _find_service_by_name(services: list, name: str):
    """Find a service by approximate name match."""
    name_lower = name.lower()
    for svc in services:
        if name_lower in svc.name.lower() or svc.name.lower() in name_lower:
            return svc
    # Fallback: word overlap
    name_words = set(name_lower.split())
    best_svc = None
    best_score = 0
    for svc in services:
        svc_words = set(svc.name.lower().split())
        overlap = len(name_words & svc_words)
        if overlap > best_score:
            best_score = overlap
            best_svc = svc
    return best_svc if best_score > 0 else None


async def _exec_check_availability(
    args: dict, business_id: uuid.UUID, services: list
) -> dict:
    """Execute check_availability tool."""
    svc = _find_service_by_name(services, args["service_name"])
    if not svc:
        available = ", ".join(s.name for s in services)
        return {"error": f"Servicio no encontrado. Servicios disponibles: {available}"}

    try:
        target_date = date.fromisoformat(args["date"])
    except (ValueError, KeyError):
        return {"error": "Fecha invalida. Usa formato YYYY-MM-DD."}

    async with async_session_factory() as db:
        slots = await get_available_slots(db, business_id, target_date, svc.id)

    if not slots:
        return {
            "service": svc.name,
            "date": args["date"],
            "available_slots": [],
            "message": "No hay horarios disponibles para esa fecha.",
        }

    return {
        "service": svc.name,
        "date": args["date"],
        "available_slots": [s["start"] for s in slots],
    }


async def _exec_create_booking(
    args: dict, business_id: uuid.UUID, client_id: uuid.UUID, services: list
) -> dict:
    """Execute create_booking tool."""
    svc = _find_service_by_name(services, args["service_name"])
    if not svc:
        return {"error": "Servicio no encontrado."}

    try:
        target_date = date.fromisoformat(args["date"])
        hour, minute = map(int, args["time"].split(":"))
        start_at = datetime.combine(target_date, time(hour, minute), tzinfo=timezone.utc)
    except (ValueError, KeyError) as e:
        return {"error": f"Fecha u hora invalida: {e}"}

    try:
        async with async_session_factory() as db:
            appointment = await create_appointment(
                db,
                business_id=business_id,
                service_id=svc.id,
                start_at=start_at,
                client_id=client_id,
                source="telegram",
            )
            await db.commit()
        return {
            "success": True,
            "service": svc.name,
            "date": args["date"],
            "time": args["time"],
            "appointment_id": str(appointment.id),
        }
    except ValueError as exc:
        return {"error": str(exc)}


async def _exec_list_services(services: list) -> dict:
    """Execute list_services tool."""
    return {
        "services": [
            {
                "name": s.name,
                "duration_minutes": s.duration_minutes,
                "price": float(s.price) if s.price else None,
            }
            for s in services
        ]
    }


async def _exec_cancel_appointment(
    args: dict, business_id: uuid.UUID
) -> dict:
    """Execute cancel_appointment tool."""
    try:
        appointment_id = uuid.UUID(args["appointment_id"])
    except (ValueError, KeyError):
        return {"error": "ID de cita invalido."}

    try:
        async with async_session_factory() as db:
            await cancel_appointment_service(db, appointment_id, business_id)
            await db.commit()
        return {"success": True, "message": "Cita cancelada correctamente."}
    except (LookupError, PermissionError) as exc:
        return {"error": str(exc)}


async def _exec_reschedule_appointment(
    args: dict, business_id: uuid.UUID
) -> dict:
    """Execute reschedule_appointment tool -- atomic UPDATE, no duplicate."""
    try:
        appointment_id = uuid.UUID(args["appointment_id"])
    except (ValueError, KeyError):
        return {"error": "ID de cita invalido."}

    try:
        target_date = date.fromisoformat(args["new_date"])
        hour, minute = map(int, args["new_time"].split(":"))
        new_start_at = datetime.combine(target_date, time(hour, minute), tzinfo=timezone.utc)
    except (ValueError, KeyError) as e:
        return {"error": f"Fecha u hora invalida: {e}"}

    try:
        async with async_session_factory() as db:
            appt = await reschedule_appointment_service(
                db, appointment_id, new_start_at, business_id
            )
            await db.commit()
        return {
            "success": True,
            "message": "Cita cambiada correctamente.",
            "new_date": args["new_date"],
            "new_time": args["new_time"],
            "appointment_id": str(appt.id),
        }
    except (LookupError, PermissionError, ValueError) as exc:
        return {"error": str(exc)}


async def _exec_list_my_appointments(
    telegram_id: int, business_id: uuid.UUID
) -> dict:
    """Execute list_my_appointments tool."""
    async with async_session_factory() as db:
        appointments = await get_upcoming_appointments(db, telegram_id, business_id)

    if not appointments:
        return {"appointments": [], "message": "No tienes citas programadas."}

    return {
        "appointments": [
            {
                "id": str(appt.id),
                "service": appt.service.name if appt.service else "Servicio",
                "date": appt.start_at.strftime("%Y-%m-%d"),
                "time": appt.start_at.strftime("%H:%M"),
                "day": format_date_spanish(appt.start_at.date()),
            }
            for appt in appointments
        ]
    }


async def _execute_tool(
    tool_name: str,
    args: dict,
    business_id: uuid.UUID,
    client_id: uuid.UUID,
    telegram_id: int,
    services: list,
) -> dict:
    """Route tool call to the appropriate executor."""
    if tool_name == "check_availability":
        return await _exec_check_availability(args, business_id, services)
    elif tool_name == "create_booking":
        return await _exec_create_booking(args, business_id, client_id, services)
    elif tool_name == "list_services":
        return await _exec_list_services(services)
    elif tool_name == "cancel_appointment":
        return await _exec_cancel_appointment(args, business_id)
    elif tool_name == "reschedule_appointment":
        return await _exec_reschedule_appointment(args, business_id)
    elif tool_name == "list_my_appointments":
        return await _exec_list_my_appointments(telegram_id, business_id)
    else:
        return {"error": f"Tool desconocido: {tool_name}"}


# ---------------------------------------------------------------------------
# Main Telegram handler
# ---------------------------------------------------------------------------


async def natural_text_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle free text messages via LLM-powered conversation."""
    text = update.message.text
    telegram_id = update.effective_user.id
    business_id = uuid.UUID(settings.BUSINESS_ID)

    # Ensure user is registered
    async with async_session_factory() as db:
        client, is_new = await get_or_create_client(db, telegram_id, business_id)
        await db.commit()

    if is_new or client is None:
        await update.message.reply_text(
            "Hola! Primero necesito conocerte. Usa /start para registrarte."
        )
        return

    # Load services
    async with async_session_factory() as db:
        services = await get_active_services(db, business_id)

    if not services:
        await update.message.reply_text(
            "No hay servicios disponibles en este momento."
        )
        return

    # Build system prompt with current services
    service_dicts = [
        {
            "name": s.name,
            "duration_minutes": s.duration_minutes,
            "price": float(s.price) if s.price else None,
        }
        for s in services
    ]
    system_prompt = build_system_prompt(service_dicts)

    # Get or create conversation and add user message
    messages = get_or_create_conversation(telegram_id, system_prompt)
    messages.append({"role": "user", "content": text})

    try:
        response = await call_llm(messages, TOOLS)

        rounds = 0
        while response.get("tool_calls") and rounds < MAX_TOOL_ROUNDS:
            rounds += 1

            # Add assistant message with tool calls to history
            assistant_msg: dict = {"role": "assistant"}
            if response.get("content"):
                assistant_msg["content"] = response["content"]
            if response.get("tool_calls"):
                assistant_msg["tool_calls"] = response["tool_calls"]
            messages.append(assistant_msg)

            # Execute each tool call and add results
            for tc in response["tool_calls"]:
                func = tc.get("function", tc)
                tool_name = func.get("name", "")
                raw_args = func.get("arguments", "{}")
                if isinstance(raw_args, str):
                    try:
                        args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        args = {}
                else:
                    args = raw_args

                result = await _execute_tool(
                    tool_name, args, business_id, client.id, telegram_id, services
                )

                tool_call_id = tc.get("id", f"call_{rounds}")
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call_id,
                    "content": json.dumps(result, ensure_ascii=False),
                })

            # Call LLM again with tool results
            response = await call_llm(messages, TOOLS)

        # Final text response
        content = response.get("content", "")
        if content:
            messages.append({"role": "assistant", "content": content})
            await update.message.reply_text(content)
        else:
            # LLM returned no text -- shouldn't happen normally
            await update.message.reply_text(
                "Ya he procesado tu solicitud. Dime si necesitas algo mas."
            )

    except Exception:
        logger.exception("LLM call failed for user %s", telegram_id)
        # Reset conversation on error so next message gets a fresh start
        reset_conversation(telegram_id)
        await update.message.reply_text(FALLBACK_MESSAGE)
