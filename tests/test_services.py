import asyncio
import io
import os
import subprocess
import unittest
import wave
from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock, patch

import azure.cognitiveservices.speech as speechsdk

from app.audio import InvalidAudio, to_wav
from app.config import Settings
from app.text_into_speech import TextToSpeech
from app.translate_text import Azure, NoSpeech, ServiceError
from demo import sample_wav


class Conversion(unittest.IsolatedAsyncioTestCase):
    async def test_ogg_opus(self):
        clip = await asyncio.to_thread(
            subprocess.run,
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                "pipe:0",
                "-c:a",
                "libopus",
                "-f",
                "ogg",
                "pipe:1",
            ],
            input=sample_wav(),
            capture_output=True,
            check=True,
        )
        with wave.open(io.BytesIO(await to_wav(clip.stdout))) as out:
            self.assertEqual(out.getparams()[:4], (1, 2, 16000, 16000))

    async def test_invalid_or_too_long(self):
        for bad in [b"invalid", sample_wav(61)]:
            with self.assertRaises(InvalidAudio):
                await to_wav(bad)


class CloudTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        with patch.dict(
            os.environ,
            {
                "telegram_bot_token": "demo",
                "azure_translate_key": "test-key",
                "AZURE_REGION": "westeurope",
                "AZURE_SPEECH_KEY": "demo",
            },
            clear=True,
        ):
            self.cfg = Settings.load()
        self.http = MagicMock()
        self.response = self.http.post.return_value.__aenter__.return_value
        self.response.status = 200
        self.response.json = AsyncMock()
        self.azure = Azure(self.http, self.cfg)

    def test_settings(self):
        self.assertNotIn("test-key", repr(self.cfg))
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            Settings.load()

    async def test_single_request(self):
        self.response.json.return_value = [
            {"translations": [{"to": "pl", "text": "Cześć"}]}
        ]
        self.assertEqual(await self.azure.translate("Hi", "pl"), "Cześć")
        self.http.post.assert_called_once()
        opt = self.http.post.call_args.kwargs
        self.assertNotIn("from", opt["params"])
        self.assertFalse(opt["allow_redirects"])

    async def test_known_source(self):
        self.response.json.return_value = [
            {"translations": [{"to": "pl", "text": "Cześć"}]}
        ]
        await self.azure.translate("Hi", "pl", "en")
        self.assertEqual(self.http.post.call_args.kwargs["params"]["from"], "en")

    async def test_bad_response(self):
        for status, data in (
            (200, []),
            (200, {}),
            (200, [{"translations": []}]),
            (429, None),
        ):
            self.response.status = status
            self.response.json.return_value = data
            with self.assertRaises(ServiceError):
                await self.azure.translate("Hi", "pl")

    async def test_speech(self):
        self.response.json.return_value = {
            "RecognitionStatus": "Success",
            "DisplayText": "Łódź",
        }
        self.assertEqual(await self.azure.recognize(b"wav", "pl"), "Łódź")
        self.assertEqual(self.http.post.call_args.kwargs["params"]["language"], "pl-PL")
        self.response.json.return_value = {"RecognitionStatus": "NoMatch"}
        with self.assertRaises(NoSpeech):
            await self.azure.recognize(b"wav", "de")

    async def test_global_region(self):
        for region in ("global", "GLOBAL", "westeurope"):
            azure = Azure(self.http, replace(self.cfg, translator_region=region))
            self.response.json.return_value = [
                {"translations": [{"to": "pl", "text": "Tak"}]}
            ]
            await azure.translate("Yes", "pl")
            headers = self.http.post.call_args.kwargs["headers"]
            self.assertEqual(
                headers.get("Ocp-Apim-Subscription-Region"),
                "westeurope" if region == "westeurope" else None,
            )

    @patch("app.text_into_speech.speechsdk.SpeechSynthesizer")
    async def test_tts(self, synth):
        result = synth.return_value.speak_text_async.return_value.get.return_value
        result.reason = speechsdk.ResultReason.SynthesizingAudioCompleted
        result.audio_data = b"audio"
        self.assertEqual(
            await TextToSpeech(self.cfg).synthesize("Tak", "pl", "Zofia"), b"audio"
        )
        self.assertEqual(
            synth.call_args.kwargs["speech_config"].speech_synthesis_voice_name,
            "pl-PL-ZofiaNeural",
        )
        result.audio_data = b""
        with self.assertRaises(ServiceError):
            await TextToSpeech(self.cfg).synthesize("Tak", "pl", "Marek")
        result.reason = speechsdk.ResultReason.Canceled
        with self.assertRaises(ServiceError):
            await TextToSpeech(self.cfg).synthesize("Tak", "pl", "Marek")
