from __future__ import annotations
import logging
from telegram import Update
from telegram.ext import Application, MessageHandler, CommandHandler, filters, ContextTypes

from src.config import settings
from src.database.models import Platform
from .base import MessengerAdapter, IncomingMessage, MessageHandler as MsgHandler

logger = logging.getLogger(__name__)


class TelegramAdapter(MessengerAdapter):
    platform = Platform.TELEGRAM

    def __init__(self):
        if not settings.telegram_bot_token:
            raise ValueError("TELEGRAM_BOT_TOKEN is required")
        self.app = Application.builder().token(settings.telegram_bot_token).build()
        self._message_handler: MsgHandler | None = None

    async def start(self, on_message: MsgHandler) -> None:
        self._message_handler = on_message

        # /start command
        self.app.add_handler(CommandHandler("start", self._handle_start))

        # All text messages in private chat
        self.app.add_handler(
            MessageHandler(filters.TEXT & filters.ChatType.PRIVATE, self._handle_message)
        )

        await self.app.initialize()
        await self.app.start()
        await self.app.updater.start_polling(drop_pending_updates=True)
        logger.info("Telegram adapter started")

    async def stop(self) -> None:
        await self.app.updater.stop()
        await self.app.stop()
        await self.app.shutdown()
        logger.info("Telegram adapter stopped")

    async def _handle_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.message.reply_text(
            "Hi! I'm an async standup bot.\n\n"
            "Just write me what you did today, what you're working on, "
            "and any blockers you have.\n\n"
            "Every Saturday I'll generate a summary of your week."
        )

    async def _handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._message_handler or not update.message or not update.message.text:
            return

        user = update.effective_user
        msg = IncomingMessage(
            platform=Platform.TELEGRAM,
            user_id=str(user.id),
            username=user.username,
            display_name=user.full_name,
            text=update.message.text,
            raw_data=update.to_dict(),
        )

        try:
            await self._message_handler(msg)
            await update.message.reply_text("Recorded!")
        except Exception as e:
            logger.error(f"Error handling message: {e}")
            await update.message.reply_text("Error saving message. Please try again.")

    async def send_message(self, user_id: str, text: str) -> None:
        await self.app.bot.send_message(chat_id=int(user_id), text=text)

    async def send_to_admin(self, text: str) -> None:
        if settings.telegram_admin_id:
            await self.send_message(str(settings.telegram_admin_id), text)
        else:
            logger.warning("No admin ID configured for Telegram")
