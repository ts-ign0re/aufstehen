from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable, Awaitable

from src.database.models import Platform


@dataclass
class IncomingMessage:
    platform: Platform
    user_id: str
    username: str | None
    display_name: str | None
    text: str
    raw_data: dict | None = None


MessageHandler = Callable[[IncomingMessage], Awaitable[None]]


class MessengerAdapter(ABC):
    """Base class for messenger adapters (Telegram, Slack, etc.)"""

    platform: Platform

    @abstractmethod
    async def start(self, on_message: MessageHandler) -> None:
        """Start listening for messages"""
        pass

    @abstractmethod
    async def stop(self) -> None:
        """Stop the adapter"""
        pass

    @abstractmethod
    async def send_message(self, user_id: str, text: str) -> None:
        """Send a message to a specific user"""
        pass

    @abstractmethod
    async def send_to_admin(self, text: str) -> None:
        """Send a message to the configured admin"""
        pass
