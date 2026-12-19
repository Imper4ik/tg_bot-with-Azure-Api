"""Synteza mowy w Azure Speech. Każde żądanie ma własny obiekt konfiguracji."""

import asyncio
from xml.etree import ElementTree as ET

import azure.cognitiveservices.speech as speechsdk

from app.config import Settings
from app.languages import LANGUAGES
from app.translate_text import ServiceError

MAX_TEXT = 3000
SAMPLES = {code: language.sample for code, language in LANGUAGES.items()}


def available_voices(language: str, enable_hd: bool) -> dict[str, str]:
    entry = LANGUAGES.get(language)
    if entry is None:
        return {}
    voices = {}
    if enable_hd:
        for name in entry.hd:
            voices[f"{name} HD"] = f"{entry.locale}-{name}:MAI-Voice-2.1"
    for name in entry.voices:
        voices[name] = f"{entry.locale}-{name}Neural"
    return voices


def voice_ssml(text: str, voice_id: str) -> str:
    root = ET.Element(
        "speak",
        {
            "version": "1.0",
            "xmlns": "http://www.w3.org/2001/10/synthesis",
            "xml:lang": voice_id[:5],
        },
    )
    ET.SubElement(root, "voice", name=voice_id).text = text
    return ET.tostring(root, encoding="unicode")


class TextToSpeech:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._samples: dict[tuple[str, str], bytes] = {}
        self._locks = {
            (lang, name): asyncio.Lock()
            for lang in SAMPLES
            for name in available_voices(lang, settings.enable_hd)
        }

    async def preview(self, language: str, voice: str) -> bytes:
        """Pamiętaj tylko stałe próbki. Równoczesne odsłuchy dzielą jeden wynik."""
        key = (language, voice)
        if key not in self._locks:
            raise ValueError
        async with self._locks[key]:
            if key not in self._samples:
                self._samples[key] = await self.synthesize(
                    SAMPLES[language], language, voice
                )
            return self._samples[key]

    def _render(self, text: str, voice_id: str) -> bytes:
        cfg = self.settings
        if not cfg.speech_key or not cfg.speech_region:
            raise ServiceError
        config = speechsdk.SpeechConfig(
            subscription=cfg.speech_key, region=cfg.speech_region
        )
        config.set_speech_synthesis_output_format(
            speechsdk.SpeechSynthesisOutputFormat.Audio24Khz160KBitRateMonoMp3
        )
        config.speech_synthesis_voice_name = voice_id
        synth = speechsdk.SpeechSynthesizer(speech_config=config, audio_config=None)
        if ":MAI-Voice-" in voice_id:
            result = synth.speak_ssml_async(voice_ssml(text, voice_id)).get()
        else:
            result = synth.speak_text_async(text).get()
        if (
            result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted
            or not result.audio_data
        ):
            raise ServiceError
        return bytes(result.audio_data)

    async def synthesize(self, text: str, language: str, voice: str) -> bytes:
        voices = available_voices(language, self.settings.enable_hd)
        if voice not in voices or not text.strip() or len(text) > MAX_TEXT:
            raise ValueError
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._render, text, voices[voice]),
                timeout=60,
            )
        except RuntimeError as error:
            raise ServiceError from error
