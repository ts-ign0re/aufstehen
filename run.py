#!/usr/bin/env python3
import asyncio
import signal
from src.bot import StandupBot


async def main():
    bot = StandupBot()

    loop = asyncio.get_event_loop()

    def shutdown():
        loop.create_task(bot.stop())

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, shutdown)

    await bot.run()


if __name__ == "__main__":
    asyncio.run(main())
