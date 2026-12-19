"""Demonstracja rozmowy bez kont, sieci i opłat. Odpowiedzi chmury są przykładowe."""

import asyncio
import io
import wave
from unittest.mock import AsyncMock

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import GetFile, SendMessage, SendVoice
from aiogram.types import File, Update

from app.handlers import create_router
from app.translate_text import Translation

PHRASE = "The meeting starts at ten."
TRANSLATION = "Spotkanie zaczyna się o dziesiątej."


def sample_wav(seconds=1):
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        stream.writeframes(bytes(32000 * seconds))
    return output.getvalue()


class OfflineSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.sent = []
        self.recording = sample_wav()

    async def close(self):
        pass

    async def make_request(self, bot, method, timeout=None):
        self.sent.append(method)
        if isinstance(method, GetFile):
            return File(file_id="demo", file_unique_id="demo", file_path="demo.wav")
        return True

    async def stream_content(self, url, **kwargs):
        yield self.recording


class Demo:
    def __init__(self, favorites=None):
        self.session = OfflineSession()
        self.bot = Bot(token="123456:offline", session=self.session)
        self.dp = Dispatcher()
        self.dp.include_router(create_router(favorites))
        self.azure = AsyncMock()
        self.azure.recognize.return_value = PHRASE
        self.azure.translate.return_value = Translation(TRANSLATION, "en")
        self.tts = AsyncMock()
        self.tts.settings.enable_hd = False
        self.tts.preview.return_value = b"sample"
        self.tts.synthesize.return_value = b"demo"
        self.number = 0

    async def send(self, text=None, user=1, chat_type="private", **media):
        self.number += 1
        update = Update.model_validate(
            {
                "update_id": self.number,
                "message": {
                    "message_id": self.number,
                    "date": 1,
                    "chat": {"id": user, "type": chat_type},
                    "from": {"id": user, "is_bot": False, "first_name": "Demo"},
                    "text": text,
                    **media,
                },
            }
        )
        start = len(self.session.sent)
        await self.dp.feed_update(self.bot, update, azure=self.azure, tts=self.tts)
        return self.session.sent[start:]


async def main():
    demo = Demo()
    print("Tryb offline. Symulacja rozmowy bez połączenia z Telegramem i Azure.")
    for value in (
        "/start",
        "🗣 Nagranie → tłumaczenie z głosem",
        "🇺🇸 Angielski",
        "🇵🇱 Polski",
        "Zofia",
        None,
    ):
        print("\nUżytkownik:", value or f"[nagranie] {PHRASE}")
        media = (
            {}
            if value
            else {"voice": {"file_id": "demo", "file_unique_id": "demo", "duration": 1}}
        )
        for msg in await demo.send(value, **media):
            if isinstance(msg, SendVoice):
                print("Bot: [symulacja wiadomości głosowej]", msg.voice.filename)
            if isinstance(msg, SendMessage):
                print("Bot:", msg.text)
            if isinstance(msg, (SendMessage, SendVoice)) and msg.reply_markup:
                for row in msg.reply_markup.keyboard:
                    print("  ", "   ".join(f"[{button.text}]" for button in row))
    demo.tts.synthesize.assert_awaited_once_with(TRANSLATION, "pl", "Zofia")
    demo.azure.translate.assert_awaited_once_with(PHRASE, "pl", "en")


if __name__ == "__main__":
    asyncio.run(main())
