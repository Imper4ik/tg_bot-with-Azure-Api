"""Tekst wejściowy, pisemny przekład i głos w języku docelowym."""

import unittest

from aiogram.methods import SendMessage, SendVoice

from app import keyboards as kb
from app.languages import INTERFACES, LANGUAGES
from app.translate_text import ServiceError, Translation
from demo import Demo


def buttons(msg):
    return [b.text for row in msg.reply_markup.keyboard for b in row]


class TextDub(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.demo = Demo()
        self.azure = self.demo.azure
        self.tts = self.demo.tts
        self.azure.translate.return_value = Translation("Guten Morgen!", "ru")
        await self.demo.send("/language ru")

    async def sequence(self, *messages):
        for value in messages:
            result = await self.demo.send(value)
        return result[-1]

    async def test_button_preview_auto_language_and_repeat(self):
        start = await self.sequence("/start")
        action = "🎧 Текст → перевод с озвучкой"
        self.assertIn(action, buttons(start))
        menu = await self.sequence(action, "🇩🇪 Немецкий")
        self.assertIn("Автоопределение → Немецкий", menu.text)
        await self.sequence("▶ Katja", "Katja")
        self.tts.preview.assert_awaited_once_with("de", "Katja")
        self.azure.translate.assert_not_awaited()
        result = await self.demo.send("Доброе утро!")
        self.assertEqual([type(m) for m in result], [SendMessage, SendVoice])
        self.assertEqual(result[0].text, "Перевод\nGuten Morgen!")
        self.azure.translate.assert_awaited_once_with("Доброе утро!", "de", None)
        self.azure.recognize.assert_not_awaited()
        self.tts.synthesize.assert_awaited_once_with("Guten Morgen!", "de", "Katja")
        self.assertIn("⇄ Поменять языки", buttons(result[-1]))
        self.azure.translate.return_value = Translation("Bis bald!", "ru")
        await self.sequence("До встречи!")
        self.tts.synthesize.assert_awaited_with("Bis bald!", "de", "Katja")
        self.assertEqual(self.azure.translate.await_count, 2)

    async def test_direct_text_and_hd_on_target(self):
        self.tts.settings.enable_hd = True
        self.azure.translate.return_value = Translation("早上好！", "de")
        start = await self.sequence("Guten Morgen!")
        self.assertIn("🔊 Озвучить перевод", buttons(start))
        await self.sequence("🔊 Озвучить перевод", "zh", "▶ Lan HD", "↩ Назад", "zh")
        self.azure.translate.assert_not_awaited()
        msg = await self.sequence("Lan HD")
        self.assertIsInstance(msg, SendVoice)
        self.azure.translate.assert_awaited_once_with("Guten Morgen!", "zh-Hans", None)
        self.tts.synthesize.assert_awaited_once_with("早上好！", "zh-Hans", "Lan HD")

    async def test_direct_text_switch_off_or_cancel(self):
        await self.sequence("One", "🔊 Озвучить перевод", "/cancel")
        self.azure.translate.assert_not_awaited()
        await self.sequence("Two", "🔊 Озвучить перевод", "📝 Только текст", "fr")
        self.azure.translate.assert_awaited_once_with("Two", "fr", None)
        self.tts.synthesize.assert_not_awaited()

    async def test_reverse_choose_new_voice_then_favorite(self):
        await self.sequence("/textdub", "de", "Conrad", "Доброе утро!")
        voices = await self.sequence("⇄ Поменять языки")
        self.assertIn("Немецкий → Русский", voices.text)
        self.assertIn("Dariya", buttons(voices))
        self.assertNotIn("Conrad", buttons(voices))
        back = await self.sequence("Dariya", "/back")
        self.assertIn("Немецкий → Русский", back.text)
        self.azure.translate.return_value = Translation("Привет!")
        await self.sequence("Dariya", "Hallo", "⭐ Сохранить")
        fav = await self.sequence("/favorites")
        name = buttons(fav)[0]
        self.assertIn("Dariya", name)
        await self.sequence(name, "Hallo nochmal")
        self.azure.translate.assert_awaited_with("Hallo nochmal", "ru", "de")
        self.tts.synthesize.assert_awaited_with("Привет!", "ru", "Dariya")

    async def test_auto_favorite_keeps_detection(self):
        await self.sequence("/textdub", "de", "Katja", "Доброе утро!", "⭐ Сохранить")
        fav = await self.sequence("/favorites")
        await self.sequence(buttons(fav)[0], "Hello")
        self.azure.translate.assert_awaited_with("Hello", "de", None)
        self.assertEqual(self.tts.synthesize.await_count, 2)

    async def test_text_delivered_even_if_speech_unavailable(self):
        await self.sequence("/textdub", "de", "Katja")
        self.tts.synthesize.side_effect = ServiceError("SECRET")
        written, error = await self.demo.send("Доброе утро!")
        self.assertIn("Guten Morgen!", written.text)
        self.assertNotIn("SECRET", error.text)
        self.assertIsInstance(error, SendMessage)

    async def test_too_long_translation_is_complete_without_voice(self):
        self.azure.translate.return_value = Translation("字" * 3001)
        await self.sequence("/textdub", "zh", "Yunxi")
        result = await self.demo.send("Пример")
        self.assertEqual(
            "".join(m.text for m in result[:-1]), "Перевод\n" + "字" * 3001
        )
        self.assertIn("3000", result[-1].text)
        self.tts.synthesize.assert_not_awaited()

    async def test_localization_and_voice_availability(self):
        for ui in INTERFACES:
            self.assertIn("/textdub", kb.label("guide", ui))
            self.assertIn("textdub", [c.command for c in kb.commands(ui)])
            for code in LANGUAGES:
                data = {"action": "textdub", "target": code, "ui": ui}
                self.assertGreaterEqual(len(kb.choices("voice", ui, data)), 2)
