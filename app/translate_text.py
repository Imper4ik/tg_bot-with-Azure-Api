"""Asynchroniczne wywołania Azure Translator i Azure Speech."""

from aiohttp import ClientSession

from app.config import Settings

LOCALES = {"pl": "pl-PL", "en": "en-US", "de": "de-DE", "ru": "ru-RU"}


class ServiceError(Exception):
    pass


class NoSpeech(ServiceError):
    pass


class Azure:
    def __init__(self, http: ClientSession, settings: Settings):
        self.http = http
        self.settings = settings

    async def _post(self, url, key, headers, **options):
        if not key:
            raise ServiceError
        headers["Ocp-Apim-Subscription-Key"] = key
        async with self.http.post(
            url, headers=headers, allow_redirects=False, **options
        ) as response:
            if response.status != 200:
                raise ServiceError
            return await response.json()

    async def translate(self, text: str, target: str, source: str | None = None) -> str:
        # Bez parametru „from” Translator rozpozna język w tym samym żądaniu.
        params = {"api-version": "3.0", "to": target}
        if source:
            params["from"] = source
        cfg = self.settings
        headers = {}
        if cfg.translator_region and cfg.translator_region.lower() != "global":
            headers["Ocp-Apim-Subscription-Region"] = cfg.translator_region
        result = await self._post(
            cfg.translator_url + "/translate",
            cfg.translator_key,
            headers,
            params=params,
            json=[{"Text": text}],
        )
        try:
            item = result[0]["translations"][0]
            value = item["text"]
            if (
                item["to"].lower() != target.lower()
                or not isinstance(value, str)
                or not value.strip()
            ):
                raise ServiceError
            return value.strip()
        except (KeyError, TypeError, IndexError, AttributeError) as error:
            raise ServiceError from error

    async def recognize(self, wav: bytes, source: str) -> str:
        cfg = self.settings
        if not cfg.speech_url:
            raise ServiceError
        result = await self._post(
            cfg.speech_url + "/speech/recognition/conversation/cognitiveservices/v1",
            cfg.speech_key,
            {"Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000"},
            params={"language": LOCALES[source], "format": "simple"},
            data=wav,
        )
        if not isinstance(result, dict):
            raise ServiceError
        status = result.get("RecognitionStatus")
        if status in ("NoMatch", "InitialSilenceTimeout", "BabbleTimeout"):
            raise NoSpeech
        value = result.get("DisplayText")
        if status != "Success" or not isinstance(value, str) or not value.strip():
            raise ServiceError
        return value.strip()
