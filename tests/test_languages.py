"""Spójność katalogu Azure i nawigacja we wszystkich językach interfejsu."""

import unittest
from unittest.mock import patch

from aiogram.methods import SendVoice, SetMyCommands

from app import keyboards as kb
from app.languages import INTERFACES, LANGUAGES
from app.text_into_speech import available_voices
from demo import TRANSLATION, Demo

CLIP = {"file_id": "x", "file_unique_id": "y", "duration": 1}


def buttons(keyboard):
    return [b.text for row in keyboard.keyboard for b in row]


class Catalog(unittest.TestCase):
    def test_names_and_voice_ids(self):
        self.assertEqual(len(LANGUAGES), 40)
        self.assertEqual(len(INTERFACES), 8)
        for code, lang in LANGUAGES.items():
            with self.subTest(code=code):
                self.assertEqual(len(lang.names), len(INTERFACES))
                self.assertTrue(lang.sample.strip())
                for value in (code, lang.locale, lang.locale[:2], *lang.names):
                    self.assertEqual(kb.language_code(value.upper()), code)
                normal = available_voices(code, False)
                hd = available_voices(code, True)
                self.assertGreaterEqual(len(normal), 2)
                self.assertEqual(len(hd), len(normal) + len(lang.hd))
                for name, voice_id in hd.items():
                    self.assertTrue(voice_id.startswith(lang.locale + "-"))
                    self.assertEqual(name.endswith(" HD"), ":MAI-Voice-" in voice_id)
                self.assertEqual(set(normal), set(lang.voices))

    def test_every_language_is_reachable_without_typing(self):
        for ui in INTERFACES:
            for step, data in (
                ("source", {"action": "listen"}),
                ("spoken", {"action": "speak"}),
                ("target", {"action": "dub", "source": "de"}),
                ("target", {"action": "translate"}),
            ):
                options = kb.choices(step, ui, data)
                seen = []
                for page in range(kb.pages(step, data)):
                    keyboard = kb.options(step, ui, dict(data, page=page))
                    keys = buttons(keyboard)
                    visible = [key for key in keys if key in options.values()]
                    self.assertTrue(1 <= len(visible) <= 8)
                    self.assertEqual(kb.label("prev", ui) in keys, page > 0)
                    self.assertEqual(
                        kb.label("next", ui) in keys, page < kb.pages(step, data) - 1
                    )
                    seen.extend(visible)
                self.assertEqual(seen, list(options.values()))
                self.assertEqual(len(set(seen)), len(LANGUAGES) - int("source" in data))


class Menus(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.demo = Demo()

    async def sequence(self, *messages):
        for value in messages:
            result = await self.demo.send(value)
        return result[-1]

    async def test_language_command_shortcut(self):
        for value, code in (
            ("ru", "ru"),
            ("zh", "zh"),
            ("Deutsch", "de"),
            ("fr", "fr"),
            ("es", "es"),
        ):
            msg = await self.sequence("/language " + value)
            self.assertEqual(msg.text, kb.label("welcome", code))
        menu = await self.sequence("/language ja")
        self.assertIn("简体中文", buttons(menu.reply_markup))
        self.assertIn(kb.label("interface", "es"), menu.text)

    async def test_first_page_in_all_eight_interfaces(self):
        for ui, name in INTERFACES.items():
            with self.subTest(ui=ui):
                await self.sequence("/language")
                commands, welcome = await self.demo.send(name)
                self.assertIsInstance(commands, SetMyCommands)
                self.assertEqual(commands.commands, kb.commands(ui))
                self.assertEqual(welcome.text, kb.label("welcome", ui))
                self.assertEqual(len(set(buttons(welcome.reply_markup))), 9)
                for key in ("translate", "textdub", "speak", "listen", "audio", "dub"):
                    prompt = await self.sequence(kb.action_button(key, ui))
                    self.assertIn(kb.label(key, ui), prompt.text)
                    self.assertIn("1/5", prompt.text)
                    for code in ("de", "zh-Hans", "fr", "es"):
                        self.assertIn(
                            kb.language_button(code, ui), buttons(prompt.reply_markup)
                        )
                    await self.sequence(kb.label("cancel", ui))
        self.demo.azure.translate.assert_not_awaited()
        self.demo.tts.synthesize.assert_not_awaited()

    async def test_page_and_back_restore_correct_language(self):
        msg = await self.sequence(
            "/language", "ru", "/speak", "Ещё языки ›", "Итальянский", "Elsa"
        )
        self.assertIn("Итальянский · Elsa", msg.text)
        voice_menu = await self.sequence("↩ Назад")
        self.assertNotIn(" · Elsa", voice_menu.text)
        second_page = await self.sequence("/back")
        self.assertIn("2/5", second_page.text)
        self.assertIn("🇮🇹 Итальянский", buttons(second_page.reply_markup))
        first = await self.sequence("‹ Предыдущие")
        self.assertIn("1/5", first.text)
        await self.sequence("Español", "Elvira", "Buenos días")
        self.demo.tts.synthesize.assert_awaited_once_with("Buenos días", "es", "Elvira")

    async def test_correct_dub_source_and_target_after_back(self):
        self.demo.tts.settings.enable_hd = True
        msg = await self.sequence("/language", "ru", "/dub", "Deutsch", "zh", "Lan HD")
        self.assertIn("Немецкий → Китайский · Lan HD", msg.text)
        msg = await self.sequence("/back", "/back", "/back", "fr", "es", "Marta HD")
        self.assertIn("Французский → Испанский · Marta HD", msg.text)
        self.assertNotIn("Lan HD", msg.text)
        with patch("app.handlers.to_wav", return_value=b"wav"):
            result = await self.demo.send(voice=CLIP)
        self.demo.azure.recognize.assert_awaited_once_with(b"wav", "fr")
        self.demo.azure.translate.assert_awaited_once_with(
            "The meeting starts at ten.", "es", "fr"
        )
        self.demo.tts.synthesize.assert_awaited_once_with(TRANSLATION, "es", "Marta HD")
        self.assertIsInstance(result[-1], SendVoice)

    async def test_mandarin_codes_and_same_language_hint(self):
        msg = await self.sequence("/language", "简体中文", "/audio", "zh-CN", "zh")
        self.assertIn(kb.label("same", "zh"), msg.text)
        self.assertNotIn("🇨🇳 中文", buttons(msg.reply_markup))
        await self.sequence("德语")
        with patch("app.handlers.to_wav", return_value=b"wav"):
            await self.demo.send(voice=CLIP)
        self.demo.azure.translate.assert_awaited_once_with(
            "The meeting starts at ten.", "de", "zh-Hans"
        )
        await self.sequence("/translate", "中文", "Hello")
        self.demo.azure.translate.assert_awaited_with("Hello", "zh-Hans", None)

    async def test_invalid_language_and_direct_code_on_any_page(self):
        msg = await self.sequence("/language", "fr", "/translate", "Suivant ›", "xyz")
        self.assertIn(kb.label("unknown", "fr"), msg.text)
        self.assertIn("2/5", msg.text)
        await self.sequence("HR", "Bonjour")
        self.demo.azure.translate.assert_awaited_once_with("Bonjour", "hr", None)
        self.assertEqual((await self.sequence("/back")).text, kb.label("welcome", "fr"))

    async def test_new_voice_previews(self):
        self.demo.tts.settings.enable_hd = True
        for code, name in (
            ("de", "Mia HD"),
            ("zh-Hans", "Wei HD"),
            ("fr", "Marc HD"),
            ("es", "Marta HD"),
            ("uk", "Polina"),
        ):
            msg = await self.sequence("/speak", code)
            self.assertIn("▶ " + name, buttons(msg.reply_markup))
            preview = await self.sequence("▶ " + name)
            self.assertIsInstance(preview, SendVoice)
            self.demo.tts.preview.assert_awaited_with(code, name)
        self.demo.tts.synthesize.assert_not_awaited()
