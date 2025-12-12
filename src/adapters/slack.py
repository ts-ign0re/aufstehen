from __future__ import annotations
import logging
import asyncio
from slack_bolt.async_app import AsyncApp
from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler

from src.config import settings
from src.database.models import Platform
from .base import MessengerAdapter, IncomingMessage, MessageHandler as MsgHandler

logger = logging.getLogger(__name__)


class SlackAdapter(MessengerAdapter):
    platform = Platform.SLACK

    def __init__(self):
        if not settings.slack_bot_token or not settings.slack_app_token:
            raise ValueError("SLACK_BOT_TOKEN and SLACK_APP_TOKEN are required")

        self.app = AsyncApp(token=settings.slack_bot_token)
        self.handler: AsyncSocketModeHandler | None = None
        self._message_handler: MsgHandler | None = None

    async def start(self, on_message: MsgHandler) -> None:
        self._message_handler = on_message

        @self.app.event("message")
        async def handle_message(event, say, client):
            # Only handle DMs (im channel type)
            if event.get("channel_type") != "im":
                return

            # Ignore bot messages
            if event.get("bot_id"):
                return

            text = event.get("text", "")
            if not text:
                return

            user_id = event.get("user")

            # Get user info
            try:
                user_info = await client.users_info(user=user_id)
                user_data = user_info.get("user", {})
                username = user_data.get("name")
                display_name = user_data.get("real_name") or user_data.get("profile", {}).get(
                    "display_name"
                )
            except Exception:
                username = None
                display_name = None

            msg = IncomingMessage(
                platform=Platform.SLACK,
                user_id=user_id,
                username=username,
                display_name=display_name,
                text=text,
                raw_data=event,
            )

            try:
                await self._message_handler(msg)
                await say("Recorded!")
            except Exception as e:
                logger.error(f"Error handling Slack message: {e}")
                await say("Error saving message. Please try again.")

        @self.app.event("app_home_opened")
        async def handle_app_home(event, client):
            user_id = event["user"]
            await client.views_publish(
                user_id=user_id,
                view={
                    "type": "home",
                    "blocks": [
                        {
                            "type": "section",
                            "text": {
                                "type": "mrkdwn",
                                "text": "*Hi!* I'm an async standup bot.\n\n"
                                "Just DM me what you did today, "
                                "what you're working on, and any blockers.\n\n"
                                "Every Saturday I'll generate a summary of your week.",
                            },
                        }
                    ],
                },
            )

        self.handler = AsyncSocketModeHandler(self.app, settings.slack_app_token)
        asyncio.create_task(self.handler.start_async())
        logger.info("Slack adapter started")

    async def stop(self) -> None:
        if self.handler:
            await self.handler.close_async()
        logger.info("Slack adapter stopped")

    async def send_message(self, user_id: str, text: str) -> None:
        # Open a DM channel and send message
        response = await self.app.client.conversations_open(users=[user_id])
        channel_id = response["channel"]["id"]
        await self.app.client.chat_postMessage(channel=channel_id, text=text)

    async def send_to_admin(self, text: str) -> None:
        if settings.slack_admin_id:
            await self.send_message(settings.slack_admin_id, text)
        else:
            logger.warning("No admin ID configured for Slack")
