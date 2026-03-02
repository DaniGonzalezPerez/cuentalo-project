"""Telegram bot application setup."""
from __future__ import annotations

import logging

from telegram.ext import Application, ApplicationBuilder, CommandHandler, MessageHandler, filters

from backend.app.bot.handlers.booking import build_booking_conversation
from backend.app.bot.handlers.cancel import build_cancel_conversation
from backend.app.bot.handlers.help import ayuda_command, horarios_command
from backend.app.bot.handlers.my_appointments import miscitas_command
from backend.app.bot.handlers.natural_booking import natural_text_handler
from backend.app.bot.handlers.reschedule import build_reschedule_conversation
from backend.app.bot.handlers.start import build_start_conversation
from backend.app.core.config import settings

logger = logging.getLogger(__name__)


def create_bot_app() -> Application:
    """Create and configure the Telegram bot application."""
    app = ApplicationBuilder().token(settings.TELEGRAM_BOT_TOKEN).build()

    # /start conversation (registration)
    app.add_handler(build_start_conversation())

    # /reservar conversation (booking flow)
    app.add_handler(build_booking_conversation())

    # /cancelar conversation (cancellation flow)
    app.add_handler(build_cancel_conversation())

    # /cambiar conversation (reschedule flow)
    app.add_handler(build_reschedule_conversation())

    # Simple command handlers
    app.add_handler(CommandHandler("miscitas", miscitas_command))
    app.add_handler(CommandHandler("ayuda", ayuda_command))
    app.add_handler(CommandHandler("horarios", horarios_command))

    # LLM-powered natural language handler (catch-all for text, must be last)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, natural_text_handler))

    return app
