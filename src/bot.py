from __future__ import annotations
import logging
import asyncio

from sqlalchemy import select

from src.config import settings
from src.database import init_db, get_session, User, StandupMessage
from src.database.models import Platform
from src.adapters import TelegramAdapter, MessengerAdapter, IncomingMessage, get_slack_adapter
from src.services import LLMService, MessageAnalyzer
from src.scheduler import StandupScheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class StandupBot:
    def __init__(self):
        self.adapters: list[MessengerAdapter] = []
        self.llm = LLMService()
        self.analyzer = MessageAnalyzer(self.llm)
        self.scheduler: StandupScheduler | None = None

    async def setup(self):
        """Initialize database and adapters"""
        await init_db()
        logger.info("Database initialized")

        # Setup Telegram if configured
        if settings.telegram_bot_token:
            try:
                telegram = TelegramAdapter()
                self.adapters.append(telegram)
                logger.info("Telegram adapter configured")
            except ValueError as e:
                logger.warning(f"Telegram adapter not configured: {e}")

        # Setup Slack if configured
        if settings.slack_bot_token and settings.slack_app_token:
            try:
                SlackAdapter = get_slack_adapter()
                slack = SlackAdapter()
                self.adapters.append(slack)
                logger.info("Slack adapter configured")
            except (ValueError, ImportError) as e:
                logger.warning(f"Slack adapter not configured: {e}")

        if not self.adapters:
            raise RuntimeError("No messenger adapters configured! Set up Telegram or Slack.")

        self.scheduler = StandupScheduler(self.adapters)

    async def handle_message(self, msg: IncomingMessage):
        """Process incoming standup message"""
        async with get_session() as session:
            # Find or create user
            stmt = select(User).where(
                User.platform == msg.platform,
                User.platform_user_id == msg.user_id,
            )
            result = await session.execute(stmt)
            user = result.scalar_one_or_none()

            if not user:
                user = User(
                    platform=msg.platform,
                    platform_user_id=msg.user_id,
                    username=msg.username,
                    display_name=msg.display_name,
                )
                session.add(user)
                await session.flush()
                logger.info(f"New user created: {user.display_name or user.username}")
            else:
                # Update user info if changed
                if msg.username and msg.username != user.username:
                    user.username = msg.username
                if msg.display_name and msg.display_name != user.display_name:
                    user.display_name = msg.display_name

            # Analyze sentiment
            analysis = await self.analyzer.analyze_sentiment(msg.text)

            # Save message
            standup = StandupMessage(
                user_id=user.id,
                content=msg.text,
                sentiment_score=analysis.get("sentiment_score"),
                is_suspicious_duplicate=analysis.get("is_low_effort", False),
            )
            session.add(standup)

            logger.info(
                f"Message saved from {user.display_name or user.username}, "
                f"sentiment: {analysis.get('sentiment_score')}"
            )

    async def start(self):
        """Start the bot"""
        await self.setup()

        # Start all adapters
        for adapter in self.adapters:
            await adapter.start(self.handle_message)

        # Start scheduler
        self.scheduler.start()

        logger.info("Standup bot started!")

    async def stop(self):
        """Stop the bot"""
        if self.scheduler:
            self.scheduler.stop()

        for adapter in self.adapters:
            await adapter.stop()

        logger.info("Standup bot stopped")

    async def run(self):
        """Run the bot until interrupted"""
        await self.start()

        try:
            # Keep running until interrupted
            while True:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            await self.stop()


async def main():
    bot = StandupBot()
    await bot.run()


if __name__ == "__main__":
    asyncio.run(main())
