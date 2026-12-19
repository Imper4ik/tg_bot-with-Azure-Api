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

ICONS = {
    "translate": "📝",
    "textdub": "🎧",
    "speak": "🔊",
    "listen": "🎙",
    "audio": "📄",
    "dub": "🗣",
}
PREVIEW = "▶ "
PAGE_SIZE = 8
LANGUAGE_STEPS = {"source", "spoken", "target"}
TEXT_TRANSLATIONS = {"translate", "textdub"}
SPOKEN_TRANSLATIONS = {"dub", "textdub"}
FLOWS = {
    "textdub": ("target", "voice", "send"),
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
ROWS = (
    ("translate", "speak"),
    ("textdub",),
    ("listen",),
    ("audio",),
    ("dub",),
    ("favorites",),
    ("language", "help"),
)
COMMANDS = (
    "start",
    "translate",
    "textdub",
    "listen",
    "audio",
    "dub",
    "speak",
    "language",
    "favorites",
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


def action_button(action, ui):
    name = label(action, ui)
    return f"{ICONS[action]} {name}" if action in ICONS else name


def flag(code):
    country = LANGUAGES[code].locale.split("-")[-1]
    return "".join(chr(ord("🇦") + ord(c) - ord("A")) for c in country)


def language_button(code, ui):
    return f"{flag(code)} {LANGUAGES[code].name(ui)}"


def keyboard(rows, placeholder=None):
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t) for t in row] for row in rows],
        resize_keyboard=True,
        input_field_placeholder=placeholder,
    )


def menu(ui):
    return keyboard([[action_button(k, ui) for k in row] for row in ROWS])


def choices(step, ui, data):
    if step == "interface":
        return INTERFACES
    if step == "voice":
        voices = available_voices(
            data.get("target") or data["source"], data.get("hd", False)
        )
        return {v: v for v in voices}
    if step in LANGUAGE_STEPS:
        return {
            code: language_button(code, ui)
            for code in LANGUAGES
            if step != "target" or code != data.get("source")
        }
    return {}


def language_code(value):
    """Przyjmuj nazwę w każdym języku menu, skrót lub pełny kod usługi."""
    text = value.strip().casefold()
    if len(text) > 2 and all("🇦" <= c <= "🇿" for c in text[:2]):
        text = text[2:].strip()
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
    if selected and action in TEXT_TRANSLATIONS and "source" not in data:
        selected.insert(0, label("auto", ui))
    if selected:
        route = " → ".join(selected)
        if "voice" in data:
            route += " · " + data["voice"]
        lines.append(route)
    hint = "fixed_input" if step == "send" and "source" in data else step
    lines.extend(["", label(hint, ui)])
    if step in LANGUAGE_STEPS:
        lines.append(
            label("page", ui).format(
                page=data.get("page", 0) + 1, pages=pages(step, data)
            )
        )
    if data.get("pending"):
        lines.append(label("pending", ui))
    return "\n".join(lines)


def text_mode_switch(step, ui, data):
    if step == "target" and data.get("pending") and data["action"] in TEXT_TRANSLATIONS:
        return label("voice_on" if data["action"] == "translate" else "voice_off", ui)
    return None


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
    switch = text_mode_switch(step, ui, data)
    if switch:
        rows.insert(0, [switch])
    if reversible(data) and not data.get("pending"):
        rows.append([label("swap", ui)])
    controls = [label("cancel", ui)]
    if step != FLOWS[data["action"]][0] or (step == "source" and data.get("pending")):
        controls.insert(0, label("back", ui))
    return keyboard(rows + [controls])


def incoming_audio(ui):
    return keyboard(
        [[action_button(key, ui)] for key in ("listen", "audio", "dub")]
        + [[label("cancel", ui)]]
    )


def summary(data):
    codes = [data[k] for k in ("source", "target") if k in data]
    parts = [f"{flag(code)} {code[:2].upper()}" for code in codes]
    if data["action"] in TEXT_TRANSLATIONS and "source" not in data:
        parts.insert(0, "🌐")
    voice = " · " + data["voice"] if data.get("voice") else ""
    return ICONS[data["action"]] + " " + " → ".join(parts) + voice


def again(data):
    if data.get("detected") in LANGUAGES and "source" not in data:
        return "🔁 " + summary({**data, "source": data["detected"]})
    return "🔁 " + summary(data)


def reversible(data):
    source = data.get("source") or data.get("detected")
    return source in LANGUAGES and data.get("target") and source != data["target"]


def after(ui, data):
    controls = [label("favorites" if data.get("saved") else "save", ui)]
    if reversible(data):
        controls.insert(0, label("swap", ui))
    return keyboard([[again(data)], controls, [label("home", ui)]], label("again", ui))


def favorite_rows(items, ui):
    rows = [[summary(item), f"✕ {i}"] for i, item in enumerate(items, 1)]
    return keyboard([*rows, [label("home", ui)]])
