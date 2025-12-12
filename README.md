# Standup Bot

Async standup bot for Telegram and Slack that replaces daily meetings with text-based updates. Uses AI to analyze sentiment, detect low-effort "checkbox" reports, and generate weekly/monthly summaries.

## Features

- **Multi-platform**: Telegram and Slack adapters
- **Sentiment Analysis**: Tracks emotional state (1-10 scale)
- **Duplicate Detection**: Flags repetitive standups
- **AI Summaries**: Weekly and monthly reports via OpenRouter
- **Scheduled Reports**: Auto-delivery to admin

## Architecture

```
                    +------------------+
                    |     ADAPTERS     |
                    +------------------+
                    |                  |
               +--------+        +-------+
               |Telegram|        | Slack |
               +---+----+        +---+---+
                   |                 |
                   +--------+--------+
                            |
                            v
                   +----------------+
                   |MessengerAdapter|
                   |   (base.py)    |
                   +-------+--------+
                           |
                           v
                    +--------------+
                    | CORE bot.py  |
                    +--------------+
                    | - Messages   |
                    | - Users      |
                    | - Sentiment  |
                    +------+-------+
                           |
          +----------------+----------------+
          |                |                |
          v                v                v
    +----------+     +----------+     +-----------+
    | DATABASE |     | SERVICES |     | SCHEDULER |
    +----------+     +----------+     +-----------+
```

## Database Models

```
+---------------+       +------------------+
|     User      |       |  StandupMessage  |
+---------------+       +------------------+
| id            |<---+  | id               |
| platform      |    |  | user_id (FK)     |----+
| platform_id   |    |  | content          |
| username      |    |  | sentiment_score  |
| display_name  |    |  | is_suspicious    |
+---------------+    |  | created_at       |
                     |  +------------------+
                     |
+----------------+   |  +------------------+
| WeeklySummary  |   |  | MonthlySummary   |
+----------------+   |  +------------------+
| id             |   |  | id               |
| user_id (FK)   |---+  | month            |
| week_start     |      | year             |
| week_end       |      | summary          |
| summary        |      | team_sentiment   |
| avg_sentiment  |      | flagged_users    |
| dup_warning    |      +------------------+
+----------------+
```

## Services

```
+----------------+         +-------------------+
|   LLMService   |         |  MessageAnalyzer  |
+----------------+         +-------------------+
| - OpenRouter   |-------->| - sentiment()     |
| - complete()   |         | - duplicates()    |
| - complete_json|         | - similarity()    |
+----------------+         +-------------------+

+------------------------------------------+
|            SummaryService                |
+------------------------------------------+
| - generate_weekly_summary(user, dates)   |
| - generate_monthly_summary(month, year)  |
+------------------------------------------+
```

## Scheduler

```
+------------------------------------------+
|           StandupScheduler               |
+------------------------------------------+
|                                          |
|  Saturday 00:00 --> run_weekly_summaries |
|    - Summary per user                    |
|    - Check duplicates                    |
|    - Send to admin                       |
|                                          |
|  1st of month   --> run_monthly_summary  |
|    - Aggregate weekly data               |
|    - Team sentiment overview             |
|    - Flag users needing attention        |
|    - Send to admin                       |
+------------------------------------------+
```

## Data Flow

```
User sends message          Scheduler triggers
        |                          |
        v                          v
  +-----------+              +-----------+
  | Telegram/ |              |  Weekly/  |
  |   Slack   |              |  Monthly  |
  +-----+-----+              +-----+-----+
        |                          |
        v                          v
  +-----------+              +-----------+
  |  Analyze  |              | Generate  |
  | Sentiment |              |  Summary  |
  +-----+-----+              +-----+-----+
        |                          |
        v                          v
  +-----------+              +-----------+
  |  Save to  |              |  Send to  |
  | Database  |              |   Admin   |
  +-----------+              +-----------+
```

## Project Structure

```
bot/
├── run.py              # Entry point
├── pyproject.toml      # Dependencies
├── .env                # Config (from .env.example)
├── standup.db          # SQLite (auto-created)
│
└── src/
    ├── config.py       # Settings
    ├── bot.py          # Main bot class
    ├── scheduler.py    # Scheduled tasks
    │
    ├── adapters/
    │   ├── base.py     # Abstract adapter
    │   ├── telegram.py
    │   └── slack.py
    │
    ├── database/
    │   ├── models.py   # SQLAlchemy models
    │   └── session.py  # DB session
    │
    └── services/
        ├── llm.py      # OpenRouter client
        ├── analyzer.py # Sentiment & duplicates
        └── summary.py  # Summary generation
```

## Installation

```bash
# Install dependencies
pip install python-telegram-bot sqlalchemy aiosqlite \
    httpx apscheduler pydantic pydantic-settings greenlet

# Create config
cp .env.example .env
# Edit .env with your tokens
```

## Configuration

```env
# Telegram
TELEGRAM_BOT_TOKEN=your_token
TELEGRAM_ADMIN_ID=your_user_id

# Slack (optional)
SLACK_BOT_TOKEN=xoxb-...
SLACK_APP_TOKEN=xapp-...
SLACK_ADMIN_ID=U0123456789

# OpenRouter (required)
OPENROUTER_API_KEY=your_key
OPENROUTER_MODEL=openai/gpt-4o-mini

# Database
DATABASE_URL=sqlite+aiosqlite:///./standup.db

# Timezone
TIMEZONE=Europe/Moscow
```

## Usage

```bash
python run.py
```

### User Flow

1. User sends `/start` to the bot
2. User writes daily standup messages
3. Bot responds "Recorded!" and analyzes sentiment
4. Weekly/monthly summaries sent to admin

### Scheduled Reports

| Schedule           | Report                  |
|--------------------|-------------------------|
| Saturday 00:00     | Weekly summary per user |
| 1st of month 00:00 | Monthly team summary    |

### Report Warnings

- Low sentiment (< 4/10) - burnout risk
- Duplicate messages - low-effort updates

## API Models (OpenRouter)

| Model                      | Cost | Quality   |
|----------------------------|------|-----------|
| `openai/gpt-4o-mini`       | $    | Good      |
| `anthropic/claude-3-haiku` | $    | Good      |
| `openai/gpt-4o`            | $$   | Excellent |

## License

MIT
