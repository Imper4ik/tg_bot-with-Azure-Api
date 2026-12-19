"""Konfiguracja usług. Brak jednego klucza nie blokuje pozostałych funkcji."""

import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit


def setting(name: str, *aliases: str) -> str:
    for key in (name, *aliases):
        if value := os.getenv(key, "").strip():
            return value
    return ""


def endpoint(name: str, default: str = "") -> str:
    value = (setting(name, name.lower()) or default).rstrip("/")
    url = urlsplit(value)
    if value and (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.query
        or url.fragment
    ):
        raise ValueError(f"{name} wymaga adresu HTTPS bez parametrów.")
    return value


@dataclass(frozen=True)
class Settings:
    token: str = field(repr=False)
    translator_key: str = field(repr=False)
    translator_region: str
    translator_url: str
    speech_key: str = field(repr=False)
    speech_url: str
    speech_region: str
    enable_hd: bool = False

    @classmethod
    def load(cls):
        token = setting("TELEGRAM_BOT_TOKEN", "telegram_bot_token")
        if not token:
            raise ValueError("Ustaw TELEGRAM_BOT_TOKEN w pliku .env.")
        region = setting("AZURE_REGION", "AZURE_SPEECH_REGION")
        speech = endpoint("AZURE_SPEECH_ENDPOINT")
        if speech:
            speech += "/stt"
        elif region:
            if not re.fullmatch(r"[a-z0-9-]+", region):
                raise ValueError("Sprawdź nazwę regionu AZURE_REGION.")
            speech = f"https://{region}.stt.speech.microsoft.com"
        return cls(
            token=token,
            translator_key=setting("AZURE_TRANSLATE_KEY", "azure_translate_key"),
            translator_region=setting(
                "AZURE_TRANSLATE_REGION", "azure_translate_region"
            ),
            translator_url=endpoint(
                "AZURE_TRANSLATE_ENDPOINT",
                "https://api.cognitive.microsofttranslator.com",
            ),
            speech_key=setting("AZURE_SPEECH_KEY"),
            speech_url=speech,
            speech_region=region,
            enable_hd=setting("AZURE_HD_VOICES").lower() in {"1", "true"},
        )
