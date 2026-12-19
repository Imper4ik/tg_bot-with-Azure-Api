"""Teksty i klawiatury Telegrama. Pierwszą wersją językową jest polska."""

from aiogram.types import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from app.languages import INTERFACES, LANGUAGES
from app.messages import COPY
from app.text_into_speech import available_voices

PREVIEW = "▶ "
PAGE_SIZE = 8
LANGUAGE_STEPS = {"source", "spoken", "target"}
FLOWS = {
    "translate": ("target", "send"),
    "speak": ("spoken", "voice", "read"),
    "listen": ("source", "record"),
    "audio": ("source", "target", "record"),
    "dub": ("source", "target", "voice", "record"),
    "language": ("interface",),
}
# Poprzednie klawiatury mogą pozostać w czacie po aktualizacji.
LEGACY_BUTTONS = {
    "Przetłumacz tekst": "translate",
    "Odczytaj tekst": "speak",
    "Zapisz mowę jako tekst": "listen",
    "Transcribe audio": "listen",
    "Расшифровать речь": "listen",
    "Przetłumacz nagranie": "audio",
    "Translate audio": "audio",
    "Перевести запись": "audio",
    "Przetłumacz i odczytaj": "dub",
    "Translate audio and read aloud": "dub",
    "Перевести и озвучить": "dub",
    "Język menu": "language",
    "Menu language": "language",
    "Язык меню": "language",
    "Pomoc": "help",
    "Help": "help",
    "Помощь": "help",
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
    if step in LANGUAGE_STEPS:
        return {
            code: language.name(ui)
            for code, language in LANGUAGES.items()
            if step != "target" or code != data.get("source")
        }
    return {}


def language_code(value):
    """Przyjmuj nazwę w każdym języku menu, skrót lub pełny kod usługi."""
    text = value.strip().casefold()
    for code, lang in LANGUAGES.items():
        aliases = (code, lang.locale, lang.locale[:2], *lang.names)
        if any(text == name.casefold() for name in aliases):
            return code
    return {"cn": "zh-Hans", "no": "nb", "简体中文": "zh-Hans"}.get(text)


def pages(step, data):
    count = len(LANGUAGES) - int(step == "target" and "source" in data)
    return (count + PAGE_SIZE - 1) // PAGE_SIZE


def instruction(step, ui, data):
    action = data["action"]
    flow = FLOWS[action]
    lines = [f"{flow.index(step) + 1}/{len(flow)} · {label(action, ui)}"]
    selected = [LANGUAGES[data[k]].name(ui) for k in ("source", "target") if k in data]
    if selected and action == "translate":
        selected.insert(0, label("auto", ui))
    if selected:
        route = " → ".join(selected)
        if "voice" in data:
            route += " · " + data["voice"]
        lines.append(route)
    lines.extend(["", label(step, ui)])
    if step in LANGUAGE_STEPS:
        lines.append(
            label("page", ui).format(
                page=data.get("page", 0) + 1, pages=pages(step, data)
            )
        )
    return "\n".join(lines)


def options(step, ui, data):
    names = list(choices(step, ui, data).values())
    if step == "voice":
        rows = [[name, PREVIEW + name] for name in names]
    else:
        page = data.get("page", 0)
        if step in LANGUAGE_STEPS:
            names = names[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]
        rows = [names[i : i + 2] for i in range(0, len(names), 2)]
        if step in LANGUAGE_STEPS:
            paging = []
            if page:
                paging.append(label("prev", ui))
            if page + 1 < pages(step, data):
                paging.append(label("next", ui))
            if paging:
                rows.append(paging)
    controls = [label("cancel", ui)]
    if step != FLOWS[data["action"]][0]:
        controls.insert(0, label("back", ui))
    return keyboard(rows + [controls])
