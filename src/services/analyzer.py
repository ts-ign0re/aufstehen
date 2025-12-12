import logging
from difflib import SequenceMatcher

from .llm import LLMService

logger = logging.getLogger(__name__)

SENTIMENT_PROMPT = """Analyze the emotional state/sentiment of this standup message.
Rate on a scale from 1 to 10 where:
- 1-3: Negative (frustrated, stressed, burnt out, blocked, overwhelmed)
- 4-5: Slightly negative or neutral-negative
- 6-7: Neutral to slightly positive
- 8-10: Positive (motivated, excited, productive, enthusiastic)

Also detect if this seems like a low-effort "checkbox" message (отписка) -
a message that says very little about actual work or progress.

Message to analyze:
{message}

Respond in JSON format:
{{
    "sentiment_score": <1-10>,
    "sentiment_reason": "<brief explanation in Russian>",
    "is_low_effort": <true/false>,
    "low_effort_reason": "<explanation if true, else null>"
}}"""

DUPLICATE_ANALYSIS_PROMPT = """Compare these standup messages from the same person across different days.
Determine if they show real progress or seem like copy-paste "отписки" (checkbox updates with no real content).

Messages (chronological order):
{messages}

Analyze:
1. Is there meaningful progress between messages?
2. Are the tasks/activities different each day?
3. Does it look like genuine work updates or repetitive filler?

Respond in JSON:
{{
    "has_real_progress": <true/false>,
    "similarity_score": <0.0-1.0, where 1.0 is identical>,
    "is_suspicious": <true/false>,
    "explanation": "<brief explanation in Russian>"
}}"""


class MessageAnalyzer:
    def __init__(self, llm: LLMService):
        self.llm = llm

    async def analyze_sentiment(self, message: str) -> dict:
        """Analyze sentiment of a single message"""
        try:
            result = await self.llm.complete_json(SENTIMENT_PROMPT.format(message=message))
            return result
        except Exception as e:
            logger.error(f"Sentiment analysis failed: {e}")
            return {"sentiment_score": 5, "is_low_effort": False}

    def calculate_text_similarity(self, text1: str, text2: str) -> float:
        """Calculate simple text similarity ratio"""
        return SequenceMatcher(None, text1.lower(), text2.lower()).ratio()

    async def analyze_duplicates(self, messages: list[str]) -> dict:
        """Analyze if messages across days are suspiciously similar"""
        if len(messages) < 2:
            return {"has_real_progress": True, "is_suspicious": False, "similarity_score": 0.0}

        # Quick check: simple text similarity
        avg_similarity = 0.0
        comparisons = 0
        for i in range(len(messages) - 1):
            avg_similarity += self.calculate_text_similarity(messages[i], messages[i + 1])
            comparisons += 1
        avg_similarity /= comparisons if comparisons > 0 else 1

        # If high similarity, use LLM for deeper analysis
        if avg_similarity > 0.6:
            try:
                formatted_msgs = "\n---\n".join(
                    [f"Day {i+1}: {msg}" for i, msg in enumerate(messages)]
                )
                result = await self.llm.complete_json(
                    DUPLICATE_ANALYSIS_PROMPT.format(messages=formatted_msgs)
                )
                return result
            except Exception as e:
                logger.error(f"Duplicate analysis failed: {e}")

        return {
            "has_real_progress": True,
            "is_suspicious": avg_similarity > 0.8,
            "similarity_score": avg_similarity,
        }
