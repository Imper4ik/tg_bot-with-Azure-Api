import asyncio
import logging
import os
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import SimpleEventIsolation
from aiogram.utils.token import TokenValidationError
from aiogram.webhook.aiohttp_server import (
    SimpleRequestHandler,
    setup_application,
)
from aiohttp import ClientSession, ClientTimeout, web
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

    domain = os.getenv("RAILWAY_PUBLIC_DOMAIN")
    secret = os.getenv("WEBHOOK_SECRET")
    port = int(os.getenv("PORT", "8080"))

    dp = Dispatcher(
        events_isolation=SimpleEventIsolation()
    )

    dp.include_router(
        create_router(
            Favorites(
                Path(__file__).with_name(".favorites.sqlite3")
            )
        )
    )

    async with (
        Bot(settings.token) as bot,
        ClientSession(timeout=ClientTimeout(total=40)) as http,
    ):
        azure = Azure(http, settings)
        tts = TextToSpeech(settings)

        await bot.set_my_commands(commands("pl"))

        if not domain:
            await bot.delete_webhook(
                drop_pending_updates=False
            )

            await dp.start_polling(
                bot,
                azure=azure,
                tts=tts,
                close_bot_session=False,
                tasks_concurrency_limit=12,
            )
            return

        if not secret:
            raise ValueError("Missing WEBHOOK_SECRET")

        app = web.Application()

        async def health(request):
            return web.Response(text="OK")

        app.router.add_get("/", health)

        SimpleRequestHandler(
            dispatcher=dp,
            bot=bot,
            secret_token=secret,
            handle_in_background=False,
            azure=azure,
            tts=tts,
        ).register(app, path="/webhook")

        setup_application(app, dp, bot=bot)

        runner = web.AppRunner(app)
        await runner.setup()

        site = web.TCPSite(
            runner,
            host="0.0.0.0",
            port=port,
        )

        try:
            await site.start()

            await bot.set_webhook(
                url=f"https://{domain}/webhook",
                secret_token=secret,
                allowed_updates=dp.resolve_used_update_types(),
                drop_pending_updates=False,
                max_connections=12,
            )

            logging.info("Webhook started")

            await asyncio.Event().wait()

        finally:
            await runner.cleanup()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    try:
        asyncio.run(main())

    except TokenValidationError:
        raise SystemExit(
            "Sprawdź TELEGRAM_BOT_TOKEN."
        ) from None

    except ValueError as error:
        raise SystemExit(str(error)) from None

    except KeyboardInterrupt:
        logging.getLogger(__name__).info(
            "Bot zakończył pracę."
        )