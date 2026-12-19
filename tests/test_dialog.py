import asyncio
import unittest
from unittest.mock import patch

from aiogram.methods import GetFile, SendAudio, SendMessage, SendVoice

from app.handlers import RateLimit
from app.keyboards import COPY, INTERFACES
from app.translate_text import NoSpeech, ServiceError, Translation
from demo import PHRASE, TRANSLATION, Demo

CLIP = {"file_id": "x", "file_unique_id": "y", "duration": 1}


class DialogTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.demo = Demo()
        self.send = self.demo.send
        self.azure = self.demo.azure

    async def sequence(self, *messages, user=1):
        for text in messages:
            result = await self.send(text, user=user)
        return result[-1]

    async def test_polish_menu(self):
        msg = await self.sequence("/start")
        self.assertIn("Co chcesz", msg.text)
        self.assertIn(
            "📄 Nagranie → tłumaczenie pisemne",
            [b.text for row in msg.reply_markup.keyboard for b in row],
        )
        for strings in COPY.values():
            self.assertEqual(len(strings), len(INTERFACES))

    async def test_cancel_and_help(self):
        for interrupt in ("/start", "/cancel", "Anuluj", "/help", "/show", "/links"):
            msg = await self.sequence("/Translate", "pl", interrupt)
            self.assertIsNotNone(msg.reply_markup)
            self.assertIn("Na jaki język", (await self.sequence("hello")).text)
        self.azure.translate.assert_not_awaited()

    async def test_interface_independent_of_language(self):
        msg = await self.sequence(
            "/language", "English", "Translate text", "Polish", "Help"
        )
        self.assertIn("Translation", msg.text)
        self.azure.translate.assert_awaited_once_with("Help", "pl", None)
        self.assertIn("Choose", (await self.sequence("/start")).text)
        self.assertIn(
            "Выберите", (await self.sequence("/language", "ru", "/cancel")).text
        )

    async def test_separate_chats(self):
        await asyncio.gather(
            self.sequence("/translate", "de", user=1),
            self.sequence("/translate", "pl", user=2),
        )
        await asyncio.gather(self.send("first", user=1), self.send("second", user=2))
        self.azure.translate.assert_any_await("first", "de", None)
        self.azure.translate.assert_any_await("second", "pl", None)

    async def test_validation(self):
        await self.sequence("/translate", "bad", "/unknown", "pl", "  ")
        self.azure.translate.assert_not_awaited()
        msg = await self.sequence(PHRASE)
        self.assertIn(TRANSLATION, msg.text)

    async def test_audio_translation(self):
        await self.sequence("/audio", "en", "en", "pl")
        messages = [
            m.text for m in await self.send(voice=CLIP) if isinstance(m, SendMessage)
        ]
        self.assertEqual(
            messages, [f"Transkrypcja\n{PHRASE}", f"Tłumaczenie\n{TRANSLATION}"]
        )
        self.azure.translate.assert_awaited_once_with(PHRASE, "pl", "en")

    async def test_transcription_without_translation(self):
        await self.sequence("/Voice_in_text", "pl")
        result = await self.send(audio=CLIP)
        self.assertIn(PHRASE, result[-1].text)
        self.assertEqual(self.azure.recognize.await_args.args[1], "pl")
        self.azure.translate.assert_not_awaited()

    async def test_no_speech_retry(self):
        self.azure.recognize.side_effect = NoSpeech
        await self.sequence("/listen", "en")
        self.assertIn("Nie rozpoznaję", (await self.send(voice=CLIP))[-1].text)
        self.azure.recognize.side_effect = None
        self.assertIn(PHRASE, (await self.send(voice=CLIP))[-1].text)

    async def test_bad_metadata_before_download(self):
        await self.sequence("/listen", "en")
        for extra in ({"duration": 61}, {"file_size": 8388609}):
            messages = await self.send(voice={**CLIP, **extra})
            self.assertFalse(any(isinstance(m, GetFile) for m in messages))
        self.azure.recognize.assert_not_awaited()

    async def test_partial_result_on_failure(self):
        self.azure.translate.side_effect = ServiceError("SECRET")
        await self.sequence("/audio", "en", "pl")
        result = await self.send(voice=CLIP)
        self.assertIn(PHRASE, result[-2].text)
        self.assertNotIn("SECRET", result[-1].text)
        self.assertIn("niedostępna", result[-1].text)

    async def test_voice_and_length(self):
        await self.sequence("/Text_to_Speech", "Polski", "Guy", "Marek", "a" * 3001)
        self.demo.tts.synthesize.assert_not_awaited()
        response = await self.sequence("Łódź")
        self.demo.tts.synthesize.assert_awaited_once_with("Łódź", "pl", "Marek")
        self.assertIsInstance(response, SendVoice)
        self.assertEqual(response.voice.data, b"demo")

    async def test_repeated_playback_uses_voice_messages_outside_music_queue(self):
        self.demo.tts.synthesize.side_effect = [b"first", b"second"]
        for text, expected in (("Raz", b"first"), ("Dwa", b"second")):
            await self.sequence("/speak", "pl", "▶ Marek", "Marek")
            result = await self.send(text)
            self.assertEqual(len(result), 1)
            self.assertIsInstance(result[0], SendVoice)
            self.assertEqual(result[0].voice.data, expected)
        sent = self.demo.session.sent
        self.assertFalse(any(isinstance(m, SendAudio) for m in sent))
        self.assertEqual(
            [m.voice.data for m in sent if isinstance(m, SendVoice)],
            [b"sample", b"first", b"sample", b"second"],
        )

    async def test_preview_keeps_voice_menu_and_blocks_disabled_hd(self):
        menu = await self.sequence("/speak", "pl")
        buttons = [b.text for row in menu.reply_markup.keyboard for b in row]
        self.assertIn("▶ Agnieszka", buttons)
        self.assertNotIn("Harper HD", buttons)
        await self.sequence("▶ Harper HD", "Harper HD", "▶ Guy")
        self.demo.tts.preview.assert_not_awaited()
        sample = await self.sequence("▶ Agnieszka")
        self.assertIsInstance(sample, SendVoice)
        self.assertEqual(sample.voice.data, b"sample")
        self.assertIn("Agnieszka", sample.caption)
        self.assertEqual(sample.reply_markup, menu.reply_markup)
        self.demo.tts.preview.assert_awaited_once_with("pl", "Agnieszka")
        await self.sequence("▶ Marek", "Agnieszka", "Dzień dobry!")
        self.demo.tts.synthesize.assert_awaited_once_with(
            "Dzień dobry!", "pl", "Agnieszka"
        )

    async def test_hd_dubbing_previews_target_in_russian_menu(self):
        self.demo.tts.settings.enable_hd = True
        menu = await self.sequence("/language", "ru", "/dub", "en", "pl")
        self.assertIn(
            "▶ Harper HD", [b.text for row in menu.reply_markup.keyboard for b in row]
        )
        await self.sequence("▶ Harper HD", "Harper HD")
        self.demo.tts.preview.assert_awaited_once_with("pl", "Harper HD")
        self.azure.translate.assert_not_awaited()
        await self.send(voice=CLIP)
        self.demo.tts.synthesize.assert_awaited_once_with(
            TRANSLATION, "pl", "Harper HD"
        )

    async def test_hd_previews_and_selection_for_all_languages(self):
        self.demo.tts.settings.enable_hd = True
        for user, (lang, first, second) in enumerate(
            (
                ("pl", "Harper HD", "Grant HD"),
                ("ru", "Masha HD", "Lev HD"),
                ("en", "Olivia HD", "Ethan HD"),
                ("de", "Mia HD", "Klaus HD"),
            ),
            start=1,
        ):
            with self.subTest(lang=lang):
                menu = await self.sequence("/speak", lang, user=user)
                rows = menu.reply_markup.keyboard
                self.assertEqual(
                    [[btn.text for btn in row] for row in rows[:2]],
                    [[name, "▶ " + name] for name in (first, second)],
                )
                for name in (first, second):
                    sample = await self.sequence("▶ " + name, user=user)
                    self.assertIsInstance(sample, SendVoice)
                    self.demo.tts.preview.assert_awaited_with(lang, name)
                await self.sequence(second, "Test", user=user)
                self.demo.tts.synthesize.assert_awaited_with("Test", lang, second)

    async def test_preview_failure_allows_another_voice(self):
        self.demo.tts.settings.enable_hd = True
        self.demo.tts.preview.side_effect = ServiceError("SECRET")
        failed = await self.sequence("/speak", "ru", "▶ Masha HD")
        self.assertNotIn("SECRET", failed.text)
        self.assertIn("inny głos", failed.text)
        await self.sequence("Dariya", "Привет")
        self.demo.tts.synthesize.assert_awaited_once_with("Привет", "ru", "Dariya")

    async def test_preview_rate_limit_and_cancel(self):
        await self.sequence("/speak", "pl")
        for _ in range(10):
            await self.send("▶ Marek")
        self.assertIn("Odczekaj", (await self.sequence("▶ Marek")).text)
        self.assertEqual(self.demo.tts.preview.await_count, 10)
        self.assertIn("Co chcesz", (await self.sequence("/cancel")).text)

    async def test_long_response(self):
        self.azure.translate.return_value = Translation("🐈" * 4500)
        await self.sequence("/translate", "pl")
        parts = await self.send("cat")
        self.assertEqual(len(parts), 3)
        self.assertEqual("".join(p.text for p in parts), "Tłumaczenie\n" + "🐈" * 4500)
        self.assertIsNotNone(parts[-1].reply_markup)


class Limits(unittest.TestCase):
    @patch("app.handlers.monotonic")
    def test_window(self, clock):
        clock.return_value = 0
        limit = RateLimit()
        self.assertTrue(all(limit.allow(1) for _ in range(10)))
        self.assertFalse(limit.allow(1))
        self.assertTrue(limit.allow(2))
        clock.return_value = 60
        self.assertTrue(limit.allow(1))
        self.assertEqual(limit.counts, {1: 1})


class DubbingTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.demo = Demo()
        for value in (
            "/start",
            "Przetłumacz i odczytaj",
            "Angielski",
            "en",
            "Polski",
            "Marek",
        ):
            await self.demo.send(value)

    async def test_target_voice(self):
        result = await self.demo.send(voice=CLIP)
        self.demo.tts.synthesize.assert_awaited_once_with(TRANSLATION, "pl", "Marek")
        self.assertIsInstance(result[-1], SendVoice)
        self.assertEqual(result[-1].voice.data, b"demo")
        self.assertFalse(any(isinstance(m, SendAudio) for m in result))

    async def test_tts_failure_preserves_translation(self):
        self.demo.tts.synthesize.side_effect = ServiceError
        result = await self.demo.send(voice=CLIP)
        self.assertIn(TRANSLATION, result[-2].text)
        self.assertIn("niedostępna", result[-1].text)

    async def test_over_limit(self):
        self.demo.azure.translate.return_value = Translation("a" * 3001)
        result = await self.demo.send(voice=CLIP)
        self.assertIn("3000", result[-1].text)
        self.demo.tts.synthesize.assert_not_awaited()
