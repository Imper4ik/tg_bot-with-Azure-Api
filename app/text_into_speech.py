"""Synteza mowy w Azure Speech. Każde żądanie ma własny obiekt konfiguracji."""

import asyncio

import azure.cognitiveservices.speech as speechsdk

from app.config import Settings
from app.translate_text import ServiceError

VOICES = {
    "pl": {"Zofia": "pl-PL-ZofiaNeural", "Marek": "pl-PL-MarekNeural"},
    "en": {"Jenny": "en-US-JennyNeural", "Guy": "en-US-GuyNeural"},
    "de": {"Katja": "de-DE-KatjaNeural", "Conrad": "de-DE-ConradNeural"},
    "ru": {"Svetlana": "ru-RU-SvetlanaNeural", "Dmitry": "ru-RU-DmitryNeural"},
}
MAX_TEXT = 3000


class TextToSpeech:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _render(self, text: str, voice_id: str) -> bytes:
        cfg = self.settings
        if not cfg.speech_key or not cfg.speech_region:
            raise ServiceError
        config = speechsdk.SpeechConfig(
            subscription=cfg.speech_key, region=cfg.speech_region
        )
        config.set_speech_synthesis_output_format(
            speechsdk.SpeechSynthesisOutputFormat.Audio16Khz32KBitRateMonoMp3
        )
        config.speech_synthesis_voice_name = voice_id
        synth = speechsdk.SpeechSynthesizer(speech_config=config, audio_config=None)
        result = synth.speak_text_async(text).get()
        if (
            result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted
            or not result.audio_data
        ):
            raise ServiceError
        return bytes(result.audio_data)

    async def synthesize(self, text: str, language: str, voice: str) -> bytes:
        if (
            voice not in VOICES.get(language, {})
            or not text.strip()
            or len(text) > MAX_TEXT
        ):
            raise ValueError
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._render, text, VOICES[language][voice]),
                timeout=60,
            )
        except RuntimeError as error:
            raise ServiceError from error
