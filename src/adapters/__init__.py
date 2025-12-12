from .base import MessengerAdapter, IncomingMessage
from .telegram import TelegramAdapter

__all__ = ["MessengerAdapter", "IncomingMessage", "TelegramAdapter"]

# Lazy import for Slack (optional dependency)
def get_slack_adapter():
    from .slack import SlackAdapter
    return SlackAdapter
