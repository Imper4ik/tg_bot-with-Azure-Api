"""Uruchomienie bota w trybie long polling."""

import asyncio
import logging
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import SimpleEventIsolation
from aiogram.utils.token import TokenValidationError
from aiohttp import ClientSession, ClientTimeout
from dotenv import load_dotenv

from app.config import Settings
from app.handlers import create_router
from app.keyboards import commands
from app.shortcuts import Favorites
from app.text_into_speech import TextToSpeech
from app.translate_text import Azure


async def main():
    load_dotenv()
    settings = Settings.load()
    dp = Dispatcher(events_isolation=SimpleEventIsolation())
    dp.include_router(
        create_router(Favorites(Path(__file__).with_name(".favorites.sqlite3")))
    )
    async with (
        Bot(settings.token) as bot,
        ClientSession(timeout=ClientTimeout(total=40)) as http,
    ):
        await bot.set_my_commands(commands("pl"))
        await dp.start_polling(
            bot,
            azure=Azure(http, settings),
            tts=TextToSpeech(settings),
            close_bot_session=False,
            tasks_concurrency_limit=12,
        )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(main())
    except TokenValidationError:
        raise SystemExit("Sprawdź TELEGRAM_BOT_TOKEN.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("Bot zakończył pracę.")
