import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiogram.methods import GetFile, SendVoice

from app import keyboards as kb
from app.languages import INTERFACES, LANGUAGES
from app.shortcuts import Favorites
from app.translate_text import Translation
from demo import PHRASE, TRANSLATION, Demo

CLIP = {"file_id": "clip-x", "file_unique_id": "f", "duration": 2}


def buttons(msg):
    return [b.text for row in msg.reply_markup.keyboard for b in row]


class QuickActions(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.demo = Demo()
        audio = patch("app.handlers.to_wav", return_value=b"wav")
        audio.start()
        self.addCleanup(audio.stop)
        await self.demo.send("/language ru")

    async def sequence(self, *items):
        for value in items:
            output = await self.demo.send(value)
        return output[-1]

    async def test_send_text_directly_reuse_and_swap(self):
        prompt = await self.sequence("How are you?")
        self.assertIn("🇫🇷 Французский", buttons(prompt))
        self.demo.azure.translate.assert_not_awaited()
        result = await self.sequence("🇫🇷 Французский")
        self.demo.azure.translate.assert_awaited_once_with("How are you?", "fr", None)
        self.assertIn("⇄ Поменять языки", buttons(result))
        await self.sequence("Any plans?")
        self.demo.azure.translate.assert_awaited_with("Any plans?", "fr", None)
        other = await self.sequence("⇄ Поменять языки")
        self.assertIn("Французский → Английский", other.text)
        self.assertIn(kb.label("fixed_input", "ru"), other.text)
        self.assertIn("🇺🇸 EN → 🇫🇷 FR", buttons(result)[0])
        self.assertEqual(self.demo.azure.translate.await_count, 2)
        await self.sequence("Bonjour")
        self.demo.azure.translate.assert_awaited_with("Bonjour", "en", "fr")
        self.assertIn("Выберите", (await self.sequence("🏠 Меню")).text)

    async def test_missing_or_same_language_hides_swap(self):
        for detected in (None, "fr", "xx"):
            self.demo.azure.translate.return_value = Translation("Test", detected)
            msg = await self.sequence("/translate", "fr", "Hello")
            self.assertNotIn(kb.label("swap", "ru"), buttons(msg))

    async def test_direct_voice_dispatch_only_after_last_selection(self):
        output = await self.demo.send(voice=CLIP)
        self.assertFalse(any(isinstance(m, GetFile) for m in output))
        self.assertIn(kb.action_button("dub", "ru"), buttons(output[-1]))
        await self.sequence(
            kb.action_button("listen", "ru"),
            "↩ Назад",
            kb.action_button("dub", "ru"),
            "de",
            "zh",
            "▶ Xiaoxiao",
        )
        self.demo.azure.recognize.assert_not_awaited()
        output = await self.demo.send("Xiaoxiao")
        self.assertIsInstance(output[-1], SendVoice)
        self.assertEqual(
            [m.file_id for m in output if isinstance(m, GetFile)], ["clip-x"]
        )
        self.demo.azure.translate.assert_awaited_once_with(PHRASE, "zh-Hans", "de")
        await self.demo.send(audio={**CLIP, "file_id": "other"})
        self.assertEqual(self.demo.tts.synthesize.await_count, 2)
        swapped = await self.sequence("⇄ Поменять языки")
        self.assertIn("Китайский → Немецкий", swapped.text)
        self.assertIn("Katja", buttons(swapped))
        self.assertNotIn("Xiaoxiao", buttons(swapped))
        await self.sequence("Katja")
        await self.demo.send(voice=CLIP)
        self.demo.azure.translate.assert_awaited_with(PHRASE, "de", "zh-Hans")
        self.demo.tts.synthesize.assert_awaited_with(TRANSLATION, "de", "Katja")

    async def test_voice_first_listen_and_audio(self):
        for mode in ("listen", "audio"):
            await self.sequence("/start")
            await self.demo.send(voice=CLIP)
            await self.sequence(kb.action_button(mode, "ru"), "fr")
            if mode == "audio":
                await self.sequence("ru")
                self.demo.azure.translate.assert_awaited_once_with(PHRASE, "ru", "fr")
            self.demo.azure.recognize.assert_awaited_with(b"wav", "fr")
        self.demo.tts.synthesize.assert_not_awaited()

    async def test_ttl_cancel_bad_media_and_groups(self):
        with patch("app.shortcuts.PENDING_SECONDS", 0):
            await self.sequence("private")
            await asyncio.sleep(0.01)
            self.assertIn("5 минут", (await self.sequence("pl")).text)
        await self.sequence("/start", "private", "/cancel", "/translate", "de")
        await self.sequence("/start")
        invalid = await self.demo.send(voice={**CLIP, "duration": 62})
        self.assertIn("формат", invalid[-1].text)
        self.assertEqual(await self.demo.send("hello", chat_type="group"), [])
        self.assertEqual(await self.demo.send(voice=CLIP, chat_type="group"), [])
        self.demo.azure.translate.assert_not_awaited()
        self.demo.azure.recognize.assert_not_awaited()

    async def test_favorite_after_restart_personal_and_removable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preferences.sqlite3"
            self.demo = Demo(Favorites(path))
            await self.sequence(
                "/language ru", "/speak", "de", "Katja", "private-content-879"
            )
            saved = await self.sequence("⭐ Сохранить")
            self.assertIn("избранное", saved.text)
            self.assertNotIn(b"private-content-879", path.read_bytes())
            self.demo = Demo(Favorites(path))
            empty = (await self.demo.send("/favorites", user=2))[-1]
            self.assertNotIn("Katja", str(empty.reply_markup))
            fav = await self.sequence("/favorites")
            name = buttons(fav)[0]
            self.assertIn("Katja", name)
            await self.sequence(name, "Guten Tag")
            self.demo.tts.synthesize.assert_awaited_once_with(
                "Guten Tag", "de", "Katja"
            )
            await self.sequence("/favorites", "✕ 1")
            self.assertEqual(await Favorites(path).update((123456, 1)), ([], False))

    async def test_when_hd_disabled_saved_voice_is_not_used(self):
        repo = Favorites()
        await repo.update(
            (123456, 1), add={"action": "speak", "source": "pl", "voice": "Harper HD"}
        )
        self.demo = Demo(repo)
        fav = await self.sequence("/favorites")
        msg = await self.sequence(buttons(fav)[0])
        self.assertIn("Zofia", buttons(msg))
        self.assertNotIn("Harper HD", buttons(msg))
        self.demo.tts.synthesize.assert_not_awaited()

    async def test_again_button_new_input_and_rate_limits(self):
        msg = await self.sequence("/speak", "es", "Elvira", "Hola")
        prompt = await self.sequence(buttons(msg)[0])
        self.assertIn("Испанский · Elvira", prompt.text)
        self.assertEqual(self.demo.tts.synthesize.await_count, 1)
        for i in range(9):
            await self.demo.send(str(i))
        blocked = await self.sequence("once more")
        self.assertIn("минуту", blocked.text)
        self.assertEqual(self.demo.tts.synthesize.await_count, 10)

    async def test_all_flags_and_ui_shortcuts(self):
        for code in LANGUAGES:
            for ui in INTERFACES:
                self.assertEqual(kb.language_code(kb.language_button(code, ui)), code)
        for ui in INTERFACES:
            await self.sequence("/language " + ui)
            start = await self.sequence(kb.action_button("translate", ui))
            self.assertIn(kb.language_button("es", ui), buttons(start))
            result = await self.sequence(kb.language_button("es", ui), "Hi")
            self.assertIn(kb.label("save", ui), buttons(result))
            self.assertIn(kb.label("home", ui), buttons(result))
            await self.sequence(kb.label("home", ui))

    async def test_favorites_deduplication_and_limit(self):
        repo = Favorites()
        for code in ("de", "de", "zh-Hans", "fr", "es", "pl", "ru"):
            rows, full = await repo.update(
                (1, 1), add={"action": "translate", "target": code}
            )
        self.assertTrue(full)
        self.assertEqual(len(rows), 5)
        self.assertEqual(await repo.update((2, 1)), ([], False))
