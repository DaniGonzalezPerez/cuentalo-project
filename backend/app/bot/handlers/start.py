"""Handler for /start -- client registration via ConversationHandler."""
from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from telegram import Update
from telegram.ext import (
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from backend.app.core.config import settings
from backend.app.core.database import async_session_factory
from backend.app.models.client import Client

logger = logging.getLogger(__name__)

# Conversation states
ASK_NAME = 0


# ---------------------------------------------------------------------------
# Business logic (testable without Telegram context)
# ---------------------------------------------------------------------------


async def get_or_create_client(
    db: AsyncSession,
    telegram_id: int,
    business_id: uuid.UUID,
    name: str | None = None,
) -> tuple[Client | None, bool]:
    """Look up or create a client by telegram_id.

    Returns (client, is_new).
    - If the client exists: (client, False)
    - If the client is new AND name is provided: (new_client, True)
    - If the client is new AND name is None: (None, True) -- caller must ask
    """
    result = await db.execute(
        select(Client).where(
            Client.business_id == business_id,
            Client.telegram_id == telegram_id,
        )
    )
    existing = result.scalar_one_or_none()
    if existing is not None:
        return existing, False

    if name is None:
        return None, True

    client = Client(
        business_id=business_id,
        telegram_id=telegram_id,
        name=name,
    )
    db.add(client)
    await db.flush()
    await db.refresh(client)
    return client, True


# ---------------------------------------------------------------------------
# Telegram handlers
# ---------------------------------------------------------------------------


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle /start -- check if user exists or ask for name."""
    telegram_id = update.effective_user.id
    business_id = uuid.UUID(settings.BUSINESS_ID)

    async with async_session_factory() as db:
        client, is_new = await get_or_create_client(db, telegram_id, business_id)
        await db.commit()

    if not is_new:
        await update.message.reply_text(
            f"\u00a1Hola {client.name}! Bienvenido/a de nuevo.\n"
            "Puedes reservar una cita con /reservar"
        )
        return ConversationHandler.END

    # New user -- ask for name
    await update.message.reply_text(
        "\u00a1Bienvenido/a! \u00bfC\u00f3mo te llamas?"
    )
    return ASK_NAME


_BOOKING_KEYWORDS = {
    "quiero", "reservar", "cita", "corte", "pelo", "barba", "tinte",
    "sabado", "domingo", "lunes", "martes", "miercoles", "jueves", "viernes",
    "manana", "hoy", "mañana",
}


async def receive_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Receive the user's name and create their Client record."""
    name = update.message.text.strip()
    if not name:
        await update.message.reply_text(
            "Por favor, escribe tu nombre para continuar."
        )
        return ASK_NAME

    # Detect booking intent mistakenly sent instead of a name
    import unicodedata, re
    normalized = re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFD", name.lower()))
    if len(name.split()) > 3 or any(kw in normalized.split() for kw in _BOOKING_KEYWORDS):
        await update.message.reply_text(
            "Antes de reservar necesito saber tu nombre. ¿Cómo te llamas? "
            "(Solo tu nombre, por ejemplo: _María_ o _Carlos_)",
            parse_mode="Markdown",
        )
        return ASK_NAME

    telegram_id = update.effective_user.id
    business_id = uuid.UUID(settings.BUSINESS_ID)

    async with async_session_factory() as db:
        client, _ = await get_or_create_client(
            db, telegram_id, business_id, name=name
        )
        await db.commit()

    await update.message.reply_text(
        f"\u00a1Gracias, {client.name}! Ya puedes reservar una cita con /reservar"
    )
    return ConversationHandler.END


def build_start_conversation() -> ConversationHandler:
    """Build the /start ConversationHandler."""
    return ConversationHandler(
        entry_points=[CommandHandler("start", start_command)],
        states={
            ASK_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_name),
            ],
        },
        fallbacks=[CommandHandler("start", start_command)],
    )
