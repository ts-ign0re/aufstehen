from __future__ import annotations
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from src.config import settings
from src.database import get_session, User
from src.services import LLMService, MessageAnalyzer, SummaryService
from src.adapters.base import MessengerAdapter

logger = logging.getLogger(__name__)


class StandupScheduler:
    def __init__(self, adapters: list[MessengerAdapter]):
        self.adapters = {a.platform: a for a in adapters}
        self.scheduler = AsyncIOScheduler(timezone=ZoneInfo(settings.timezone))
        self.llm = LLMService()
        self.analyzer = MessageAnalyzer(self.llm)
        self.summary_service = SummaryService(self.llm, self.analyzer)

    def start(self):
        # Weekly summary - every Saturday at 00:00
        self.scheduler.add_job(
            self.run_weekly_summaries,
            CronTrigger(day_of_week="sat", hour=0, minute=0),
            id="weekly_summary",
            replace_existing=True,
        )

        # Monthly summary - 1st day of each month at 00:00
        self.scheduler.add_job(
            self.run_monthly_summary,
            CronTrigger(day=1, hour=0, minute=0),
            id="monthly_summary",
            replace_existing=True,
        )

        self.scheduler.start()
        logger.info("Scheduler started")

    def stop(self):
        self.scheduler.shutdown()
        logger.info("Scheduler stopped")

    async def run_weekly_summaries(self):
        """Generate weekly summaries for all users"""
        logger.info("Starting weekly summary generation")

        tz = ZoneInfo(settings.timezone)
        now = datetime.now(tz)
        week_end = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = week_end - timedelta(days=7)

        async with get_session() as session:
            # Get all users
            stmt = select(User)
            result = await session.execute(stmt)
            users = result.scalars().all()

            all_summaries = []
            for user in users:
                try:
                    summary = await self.summary_service.generate_weekly_summary(
                        session, user, week_start, week_end
                    )
                    user_name = user.display_name or user.username or user.platform_user_id
                    all_summaries.append(f"**{user_name}**:\n{summary.summary}")

                    # Add warning if suspicious
                    if summary.duplicate_warning:
                        all_summaries[-1] += "\n⚠️ Suspicious repetitive reports!"

                    if summary.avg_sentiment and summary.avg_sentiment < 4:
                        all_summaries[-1] += f"\n⚠️ Low sentiment: {summary.avg_sentiment:.1f}/10"

                except Exception as e:
                    logger.error(f"Error generating summary for user {user.id}: {e}")

            await session.commit()

        # Send to admins
        if all_summaries:
            report = f"📊 **Weekly Report** ({week_start.strftime('%d.%m')} - {week_end.strftime('%d.%m')})\n\n"
            report += "\n\n---\n\n".join(all_summaries)

            for adapter in self.adapters.values():
                try:
                    await adapter.send_to_admin(report)
                except Exception as e:
                    logger.error(f"Error sending weekly report via {adapter.platform}: {e}")

        logger.info(f"Weekly summaries generated for {len(users)} users")

    async def run_monthly_summary(self):
        """Generate monthly summary for the whole team"""
        logger.info("Starting monthly summary generation")

        tz = ZoneInfo(settings.timezone)
        now = datetime.now(tz)

        # Previous month
        if now.month == 1:
            month = 12
            year = now.year - 1
        else:
            month = now.month - 1
            year = now.year

        async with get_session() as session:
            try:
                summary = await self.summary_service.generate_monthly_summary(session, month, year)
                await session.commit()

                report = f"📅 **Monthly Team Report** ({month:02d}/{year})\n\n"
                report += summary.summary

                if summary.team_sentiment_avg:
                    report += f"\n\n📈 Team avg sentiment: {summary.team_sentiment_avg:.1f}/10"

                if summary.flagged_users:
                    report += f"\n\n⚠️ Need attention: {summary.flagged_users}"

                for adapter in self.adapters.values():
                    try:
                        await adapter.send_to_admin(report)
                    except Exception as e:
                        logger.error(f"Error sending monthly report via {adapter.platform}: {e}")

            except Exception as e:
                logger.error(f"Error generating monthly summary: {e}")

        logger.info("Monthly summary generated")
