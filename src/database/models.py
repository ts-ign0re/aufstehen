from __future__ import annotations
from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Integer, Float, Text, ForeignKey, DateTime, Enum as SQLEnum
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
import enum


class Base(DeclarativeBase):
    pass


class Platform(enum.Enum):
    TELEGRAM = "telegram"
    SLACK = "slack"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[Platform] = mapped_column(SQLEnum(Platform))
    platform_user_id: Mapped[str] = mapped_column(String(100))
    username: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    messages: Mapped[List["StandupMessage"]] = relationship(back_populates="user")


class StandupMessage(Base):
    __tablename__ = "standup_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Analysis results
    sentiment_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 1-10 scale
    is_suspicious_duplicate: Mapped[Optional[bool]] = mapped_column(default=False)  # Low-effort flag
    duplicate_similarity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 0-1 ratio

    user: Mapped["User"] = relationship(back_populates="messages")


class WeeklySummary(Base):
    __tablename__ = "weekly_summaries"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    week_start: Mapped[datetime] = mapped_column(DateTime)
    week_end: Mapped[datetime] = mapped_column(DateTime)
    summary: Mapped[str] = mapped_column(Text)
    avg_sentiment: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    duplicate_warning: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped["User"] = relationship()


class MonthlySummary(Base):
    __tablename__ = "monthly_summaries"

    id: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[int] = mapped_column(Integer)  # 1-12
    year: Mapped[int] = mapped_column(Integer)
    summary: Mapped[str] = mapped_column(Text)  # Team summary
    team_sentiment_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    flagged_users: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list of users needing attention
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
