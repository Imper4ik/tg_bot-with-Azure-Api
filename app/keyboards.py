"""Teksty i klawiatury Telegrama. Pierwszą wersją językową jest polska."""

from aiogram.types import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from app.text_into_speech import available_voices
from app.translate_text import LOCALES

PREVIEW = "▶ "
INTERFACES = {"pl": "Polski", "en": "English", "ru": "Русский"}
LANGUAGES = {
    "pl": ("Polski", "Polish", "Польский"),
    "en": ("Angielski", "English", "Английский"),
    "de": ("Niemiecki", "German", "Немецкий"),
    "ru": ("Rosyjski", "Russian", "Русский"),
    "uk": ("Ukraiński", "Ukrainian", "Украинский"),
    "es": ("Hiszpański", "Spanish", "Испанский"),
    "fr": ("Francuski", "French", "Французский"),
    "it": ("Włoski", "Italian", "Итальянский"),
}
COPY = {
    "start": ("Menu główne", "Main menu", "Главное меню"),
    "translate": ("Przetłumacz tekst", "Translate text", "Перевести текст"),
    "dub": (
        "Przetłumacz i odczytaj",
        "Translate audio and read aloud",
        "Перевести и озвучить",
    ),
    "too_long": (
        "Tłumaczenie przekracza limit 3000 znaków. Odczytaj je w częściach.",
        "Translation exceeds 3,000 characters. Read it aloud in parts.",
        "Перевод длиннее 3000 символов. Озвучьте его по частям.",
    ),
    "listen": ("Zapisz mowę jako tekst", "Transcribe audio", "Расшифровать речь"),
    "audio": ("Przetłumacz nagranie", "Translate audio", "Перевести запись"),
    "speak": ("Odczytaj tekst", "Read aloud", "Озвучить текст"),
    "language": ("Język menu", "Menu language", "Язык меню"),
    "help": ("Pomoc", "Help", "Помощь"),
    "cancel": ("Anuluj", "Cancel", "Отмена"),
    "welcome": (
        "Co chcesz zrobić? Wybierz opcję poniżej.\n\nBot wysyła tekst i nagrania do usług Microsoft Azure. Pomiń dane poufne.",
        "Choose an option below.\n\nThe bot sends text and recordings to Microsoft Azure. Avoid sensitive data.",
        "Выберите действие.\n\nБот отправляет тексты и записи в Microsoft Azure. Не отправляйте конфиденциальные данные.",
    ),
    "guide": (
        "Wybierz funkcję i język przyciskami. Przy tłumaczeniu tekstu bot rozpoznaje język automatycznie. Przy nagraniu wskaż język mówcy.\n/start otwiera menu, /cancel przerywa wybór.\n/show wyświetla profil, /links pokazuje linki.",
        "Choose a tool and a language. Text translation detects the source automatically. For audio, choose the speaker’s language.\n/start opens the menu. /cancel stops selection.\n/show displays your profile. /links shows links.",
        "Выберите функцию и язык. При переводе текста бот сам определит исходный язык. Для записи укажите язык говорящего.\n/start открывает меню, /cancel отменяет выбор.\n/show показывает профиль, /links открывает ссылки.",
    ),
    "target": (
        "Na jaki język przetłumaczyć?",
        "Translate into which language?",
        "На какой язык перевести?",
    ),
    "source": (
        "W jakim języku jest nagranie?",
        "Which language is spoken?",
        "На каком языке запись?",
    ),
    "spoken": (
        "W jakim języku odczytać tekst?",
        "Which language should I read in?",
        "На каком языке озвучить текст?",
    ),
    "voice": (
        "Naciśnij ▶ obok imienia, aby posłuchać próbki. Wybierz imię, aby użyć głosu.",
        "Tap ▶ next to a name to hear a sample. Tap the name to choose the voice.",
        "Нажмите ▶ рядом с именем, чтобы послушать пример. Нажмите на имя, чтобы выбрать голос.",
    ),
    "voice_error": (
        "Nie udało się odtworzyć próbki. Spróbuj wybrać inny głos.",
        "Couldn't play the sample. Try a different voice.",
        "Не удалось воспроизвести пример. Попробуйте другой голос.",
    ),
    "interface": (
        "Wybierz język menu.",
        "Choose the menu language.",
        "Выберите язык меню.",
    ),
    "send": (
        "Wyślij tekst do tłumaczenia.",
        "Send the text to translate.",
        "Пришлите текст для перевода.",
    ),
    "read": (
        "Wyślij tekst do odczytania. Limit wynosi 3000 znaków.",
        "Send up to 3,000 characters to read aloud.",
        "Пришлите текст для озвучки до 3000 символов.",
    ),
    "record": (
        "Wyślij wiadomość głosową lub plik audio do 60 sekund i 8 MB.",
        "Send a voice message or audio file up to 60 seconds and 8 MB.",
        "Пришлите голосовое сообщение или аудио до 60 секунд и 8 МБ.",
    ),
    "invalid": (
        "Wybierz jedną z dostępnych opcji.",
        "Choose one of the available options.",
        "Выберите один из доступных вариантов.",
    ),
    "bad_audio": (
        "Sprawdź format i długość nagrania. Spróbuj ponownie.",
        "Check the audio format and length and try again.",
        "Проверьте формат и длину записи и повторите попытку.",
    ),
    "silence": (
        "Nie rozpoznaję słów. Sprawdź język i nagraj wiadomość ponownie.",
        "No speech detected. Check the language and record again.",
        "Речь не распознана. Проверьте язык и повторите запись.",
    ),
    "error": (
        "Usługa jest chwilowo niedostępna. Spróbuj ponownie później.",
        "Service unavailable. Try again later.",
        "Сервис недоступен. Попробуйте позже.",
    ),
    "rate": (
        "Za dużo prób. Odczekaj minutę.",
        "Too many attempts. Wait a minute.",
        "Слишком много попыток. Подождите минуту.",
    ),
    "transcript": ("Transkrypcja", "Transcript", "Расшифровка"),
    "translation": ("Tłumaczenie", "Translation", "Перевод"),
    "links": ("Przydatne linki", "Useful links", "Полезные ссылки"),
    "profile": ("Imię", "Name", "Имя"),
}
ROWS = (("translate", "speak"), ("listen",), ("audio",), ("dub",), ("language", "help"))
COMMANDS = (
    "start",
    "translate",
    "listen",
    "audio",
    "dub",
    "speak",
    "language",
    "help",
    "cancel",
)
URLS = InlineKeyboardMarkup(
    inline_keyboard=[
        [
            InlineKeyboardButton(
                text="GitHub", url="https://github.com/Imper4ik/tg_bot-with-Azure-Api"
            )
        ],
        [
            InlineKeyboardButton(
                text="YouTube", url="https://www.youtube.com/watch?v=BkxQr9BoOAQ"
            ),
            InlineKeyboardButton(text="ChatGPT", url="https://chatgpt.com"),
        ],
    ]
)


def label(key, ui):
    return COPY[key][tuple(INTERFACES).index(ui)]


def commands(ui):
    return [BotCommand(command=c, description=label(c, ui)) for c in COMMANDS]


def keyboard(rows):
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t) for t in row] for row in rows],
        resize_keyboard=True,
    )


def menu(ui):
    return keyboard([[label(k, ui) for k in row] for row in ROWS])


def choices(step, ui, data):
    if step == "interface":
        return INTERFACES
    if step == "voice":
        voices = available_voices(
            data.get("target", data["source"]), data.get("hd", False)
        )
        return {v: v for v in voices}
    if step in ("spoken", "source", "target"):
        codes = LANGUAGES if step == "target" and data["action"] != "dub" else LOCALES
        return {
            code: LANGUAGES[code][tuple(INTERFACES).index(ui)]
            for code in codes
            if step != "target" or code != data.get("source")
        }
    return {}


def options(step, ui, data):
    names = list(choices(step, ui, data).values())
    if step == "voice":
        rows = [[name, PREVIEW + name] for name in names]
    else:
        rows = [names[i : i + 2] for i in range(0, len(names), 2)]
    return keyboard(rows + [[label("cancel", ui)]])
