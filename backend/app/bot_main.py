"""Entry point for the Telegram bot process."""
import asyncio
import logging

from backend.app.bot.main import create_bot_app

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main() -> None:
    """Run the Telegram bot with polling."""
    app = create_bot_app()
    async with app:
        await app.start()
        await app.updater.start_polling()
        logger.info("Bot started -- polling for updates")
        # Run until interrupted
        await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
