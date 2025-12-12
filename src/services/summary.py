import logging
from datetime import datetime, timedelta
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import User, StandupMessage, WeeklySummary, MonthlySummary
from .llm import LLMService
from .analyzer import MessageAnalyzer

logger = logging.getLogger(__name__)

WEEKLY_SUMMARY_PROMPT = """Create a concise weekly summary for this team member based on their daily standup messages.

Person: {user_name}
Messages this week:
{messages}

Average sentiment score: {avg_sentiment}/10
{duplicate_warning}

Create a summary that includes:
1. Main accomplishments
2. Key areas of work
3. Any blockers or challenges mentioned
4. Overall productivity assessment

Keep it brief (3-5 sentences). Be factual."""

MONTHLY_SUMMARY_PROMPT = """Create a monthly team summary based on individual weekly summaries.

Month: {month_year}

Team members and their weekly summaries:
{weekly_summaries}

Flagged concerns:
{concerns}

Create a comprehensive team summary that includes:
1. Overall team progress and achievements
2. Common themes across the team
3. People who might need attention (low sentiment, repetitive updates)
4. Recommendations for the next month

Keep it professional and actionable."""


class SummaryService:
    def __init__(self, llm: LLMService, analyzer: MessageAnalyzer):
        self.llm = llm
        self.analyzer = analyzer

    async def generate_weekly_summary(
        self,
        session: AsyncSession,
        user: User,
        week_start: datetime,
        week_end: datetime,
    ) -> WeeklySummary:
        """Generate weekly summary for a single user"""
        # Get messages for the week
        stmt = (
            select(StandupMessage)
            .where(StandupMessage.user_id == user.id)
            .where(StandupMessage.created_at >= week_start)
            .where(StandupMessage.created_at < week_end)
            .order_by(StandupMessage.created_at)
        )
        result = await session.execute(stmt)
        messages = result.scalars().all()

        if not messages:
            summary = WeeklySummary(
                user_id=user.id,
                week_start=week_start,
                week_end=week_end,
                summary="No messages this week.",
                avg_sentiment=None,
                duplicate_warning=False,
            )
            session.add(summary)
            return summary

        # Calculate average sentiment
        sentiments = [m.sentiment_score for m in messages if m.sentiment_score is not None]
        avg_sentiment = sum(sentiments) / len(sentiments) if sentiments else 5.0

        # Check for duplicates
        message_texts = [m.content for m in messages]
        duplicate_analysis = await self.analyzer.analyze_duplicates(message_texts)
        has_duplicate_warning = duplicate_analysis.get("is_suspicious", False)

        # Format messages for prompt
        formatted_messages = "\n".join(
            [f"- {m.created_at.strftime('%A')}: {m.content}" for m in messages]
        )

        duplicate_warning_text = ""
        if has_duplicate_warning:
            duplicate_warning_text = (
                f"\nWARNING: Suspiciously similar messages detected "
                f"(similarity: {duplicate_analysis.get('similarity_score', 0):.0%})"
            )

        # Generate summary via LLM
        user_name = user.display_name or user.username or f"User {user.platform_user_id}"
        summary_text = await self.llm.complete(
            WEEKLY_SUMMARY_PROMPT.format(
                user_name=user_name,
                messages=formatted_messages,
                avg_sentiment=f"{avg_sentiment:.1f}",
                duplicate_warning=duplicate_warning_text,
            )
        )

        summary = WeeklySummary(
            user_id=user.id,
            week_start=week_start,
            week_end=week_end,
            summary=summary_text,
            avg_sentiment=avg_sentiment,
            duplicate_warning=has_duplicate_warning,
        )
        session.add(summary)
        return summary

    async def generate_monthly_summary(
        self,
        session: AsyncSession,
        month: int,
        year: int,
    ) -> MonthlySummary:
        """Generate monthly summary for the whole team"""
        # Get all weekly summaries for this month
        month_start = datetime(year, month, 1)
        if month == 12:
            month_end = datetime(year + 1, 1, 1)
        else:
            month_end = datetime(year, month + 1, 1)

        stmt = (
            select(WeeklySummary, User)
            .join(User)
            .where(WeeklySummary.week_start >= month_start)
            .where(WeeklySummary.week_start < month_end)
            .order_by(User.id, WeeklySummary.week_start)
        )
        result = await session.execute(stmt)
        rows = result.all()

        if not rows:
            summary = MonthlySummary(
                month=month,
                year=year,
                summary="No data for this month.",
                team_sentiment_avg=None,
                flagged_users=None,
            )
            session.add(summary)
            return summary

        # Group by user
        user_summaries: dict[int, list[tuple[User, WeeklySummary]]] = {}
        for weekly, user in rows:
            if user.id not in user_summaries:
                user_summaries[user.id] = []
            user_summaries[user.id].append((user, weekly))

        # Format for prompt
        formatted_summaries = []
        concerns = []
        all_sentiments = []

        for user_id, user_weeks in user_summaries.items():
            user = user_weeks[0][0]
            user_name = user.display_name or user.username or f"User {user.platform_user_id}"

            weeks_text = []
            for _, weekly in user_weeks:
                weeks_text.append(f"  - Week {weekly.week_start.strftime('%d.%m')}: {weekly.summary[:200]}...")
                if weekly.avg_sentiment:
                    all_sentiments.append(weekly.avg_sentiment)
                if weekly.duplicate_warning:
                    concerns.append(f"- {user_name}: suspicious repetitive reports")
                if weekly.avg_sentiment and weekly.avg_sentiment < 4:
                    concerns.append(f"- {user_name}: low sentiment ({weekly.avg_sentiment:.1f}/10)")

            formatted_summaries.append(f"**{user_name}**:\n" + "\n".join(weeks_text))

        team_sentiment = sum(all_sentiments) / len(all_sentiments) if all_sentiments else None
        concerns_text = "\n".join(concerns) if concerns else "No critical issues"

        # Generate monthly summary
        month_year = month_start.strftime("%B %Y")
        summary_text = await self.llm.complete(
            MONTHLY_SUMMARY_PROMPT.format(
                month_year=month_year,
                weekly_summaries="\n\n".join(formatted_summaries),
                concerns=concerns_text,
            )
        )

        flagged = [c.split(":")[0].strip("- ") for c in concerns] if concerns else []

        summary = MonthlySummary(
            month=month,
            year=year,
            summary=summary_text,
            team_sentiment_avg=team_sentiment,
            flagged_users=json.dumps(list(set(flagged)), ensure_ascii=False) if flagged else None,
        )
        session.add(summary)
        return summary
