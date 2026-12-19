import logging
from pathlib import Path
import tempfile
import uuid

import azure.cognitiveservices.speech as speechsdk


class TextToSpeech:
    VOICE_MAP = {
        "en": {"male": "en-US-GuyNeural", "female": "en-US-JennyNeural"},
        "ru": {"male": "ru-RU-DmitryNeural", "female": "ru-RU-SvetlanaNeural"},
        "pl": {"male": "pl-PL-MarekNeural", "female": "pl-PL-ZofiaNeural"},
        "de": {"male": "de-DE-ConradNeural", "female": "de-DE-KatjaNeural"},
    }

    def __init__(self, azure_speech_key: str, azure_region: str):
        if not azure_speech_key or not azure_region:
            raise ValueError("Задайте AZURE_SPEECH_KEY и AZURE_REGION в .env.")

        self.speech_config = speechsdk.SpeechConfig(
            subscription=azure_speech_key,
            region=azure_region,
        )
        self.speech_config.set_speech_synthesis_output_format(
            speechsdk.SpeechSynthesisOutputFormat.Audio16Khz32KBitRateMonoMp3
        )

    def synthesize_speech(
        self,
        text: str,
        language: str,
        gender: str,
        output_file: str | None = None,
    ) -> str:
        """Синтезировать речь через Azure Speech и вернуть путь к MP3."""
        if language not in self.VOICE_MAP or gender not in self.VOICE_MAP[language]:
            raise ValueError(f"Неподдерживаемый язык ({language}) или пол ({gender}).")
        if not text or not text.strip():
            raise ValueError("Введите непустой текст для озвучивания.")

        self.speech_config.speech_synthesis_voice_name = self.VOICE_MAP[language][gender]
        synthesizer = speechsdk.SpeechSynthesizer(
            speech_config=self.speech_config,
            audio_config=None,
        )
        result = synthesizer.speak_text_async(text).get()

        if result.reason == speechsdk.ResultReason.Canceled:
            details = result.cancellation_details
            logging.error("Ошибка Azure Speech: %s; %s", details.reason, details.error_details)
            raise RuntimeError(
                "Azure Speech отменил синтез речи. Проверьте ключ, регион и квоту ресурса."
            )
        if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
            raise RuntimeError(f"Azure Speech не завершил синтез речи: {result.reason}.")
        if not result.audio_data:
            raise RuntimeError("Azure Speech вернул пустой аудиофайл.")

        output_path = (
            Path(output_file)
            if output_file is not None
            else Path(tempfile.gettempdir()) / f"speech_{uuid.uuid4().hex}.mp3"
        )
        output_path.write_bytes(result.audio_data)
        return str(output_path)
