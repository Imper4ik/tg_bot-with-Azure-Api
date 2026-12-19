"""Przebieg rozmowy. Polecenia mają pierwszeństwo przed danymi użytkownika."""

import logging
import sqlite3
from collections import deque
from time import monotonic

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BotCommandScopeChat, BufferedInputFile, CallbackQuery, Message
from aiohttp import ClientError

from app import keyboards as kb
from app.audio import MAX_BYTES, MAX_SECONDS, InvalidAudio, to_wav
from app.keyboards import label
from app.shortcuts import Favorites, Input, Pending, route
from app.text_into_speech import MAX_TEXT, TextToSpeech
from app.translate_text import Azure, NoSpeech, ServiceError

logger = logging.getLogger(__name__)


class Dialog(StatesGroup):
    incoming = State()
    favorites = State()
    interface = State()
    target = State()
    source = State()
    spoken = State()
    voice = State()
    send = State()
    read = State()
    record = State()


ALIASES = {
    "voice_in_text": "listen",
    "text_to_speech": "speak",
    "handle_audio_to_speech": "audio",
    "language_interface": "language",
}
ACTIONS = (*kb.COMMANDS, "links", "show", *ALIASES)
BUTTONS = kb.LEGACY_BUTTONS | {
    name: k
    for k in kb.COMMANDS
    for ui in kb.INTERFACES
    for name in (label(k, ui), kb.action_button(k, ui))
}


class RateLimit:
    """Liczy próby wysłania danych do usług, bez obciążania nawigacji."""

    def __init__(self):
        self.events = deque()
        self.counts = {}

    def allow(self, user_id):
        now = monotonic()
        while self.events and self.events[0][0] <= now - 60:
            _, user = self.events.popleft()
            self.counts[user] -= 1
            if not self.counts[user]:
                del self.counts[user]
        if self.counts.get(user_id, 0) >= 10:
            return False
        self.events.append((now, user_id))
        self.counts[user_id] = self.counts.get(user_id, 0) + 1
        return True


async def reset(state, ui):
    await state.set_state(None)
    await state.set_data({"ui": ui})


async def prompt(message, state, step, warning=None):
    data = await state.get_data()
    ui = data.get("ui", "pl")
    await state.set_state(getattr(Dialog, step))
    text = kb.instruction(step, ui, data)
    if warning:
        text = label(warning, ui) + "\n" + text
    await message.answer(text, reply_markup=kb.options(step, ui, data))


async def set_interface(message, state, ui):
    await reset(state, ui)
    if message.chat.type == "private":
        try:
            await message.bot.set_my_commands(
                kb.commands(ui), scope=BotCommandScopeChat(chat_id=message.chat.id)
            )
        except TelegramAPIError:
            logger.warning("Nie udało się odświeżyć listy komend.")
    await message.answer(label("welcome", ui), reply_markup=kb.menu(ui))


async def navigation(
    message: Message, state: FSMContext, tts: TextToSpeech, command=None
):
    action = command.command.lower() if command else BUTTONS[message.text]
    action = ALIASES.get(action, action)
    ui = (await state.get_data()).get("ui", "pl")
    await reset(state, ui)
    if action == "language" and command and command.args:
        code = kb.language_code(command.args)
        if code:
            ui_code = kb.LANGUAGES[code].locale[:2]
            if ui_code in kb.INTERFACES:
                return await set_interface(message, state, ui_code)
    if action in kb.FLOWS:
        await state.update_data(action=action, hd=tts.settings.enable_hd)
        return await prompt(message, state, kb.FLOWS[action][0])
    if action == "links":
        await message.answer(label("links", ui), reply_markup=kb.URLS)
    if action == "show":
        text = f"{label('profile', ui)}: {message.from_user.first_name}\nID: {message.from_user.id}"
    else:
        text = label("guide" if action == "help" else "welcome", ui)
    await message.answer(text, reply_markup=kb.menu(ui))


async def legacy_interface(call: CallbackQuery, state: FSMContext):
    await call.answer()
    if isinstance(call.message, Message):
        await set_interface(call.message, state, call.data.removeprefix("language_"))


def field_for(step):
    return "source" if step == "spoken" else step


async def back(message: Message, state: FSMContext):
    data = await state.get_data()
    ui = data.get("ui", "pl")
    current = await state.get_state()
    if current and data.get("action") in kb.FLOWS:
        flow = kb.FLOWS[data["action"]]
        index = flow.index(current.split(":")[-1])
        if not index and data.get("pending") and flow[0] == "source":
            data.pop("action")
            await state.set_data(data)
            await state.set_state(Dialog.incoming)
            return await message.answer(
                label("received", ui), reply_markup=kb.incoming_audio(ui)
            )
        if index:
            previous = flow[index - 1]
            data.pop(field_for(previous), None)
            if previous == "target" and data["action"] in kb.TEXT_TRANSLATIONS:
                data.pop("source", None)
            data["page"] = data.get("history", {}).get(previous, 0)
            await state.set_data(data)
            return await prompt(message, state, previous)
    await reset(state, ui)
    await message.answer(label("welcome", ui), reply_markup=kb.menu(ui))


async def select(message, state, step, data):
    ui = data["ui"]
    text = (message.text or "").strip().casefold()
    switch = kb.text_mode_switch(step, ui, data)
    if switch and text == switch.casefold():
        action = "textdub" if data["action"] == "translate" else "translate"
        await state.update_data(action=action)
        return await prompt(message, state, step)
    if step in kb.LANGUAGE_STEPS:
        arrows = {label("prev", ui).casefold(): -1, label("next", ui).casefold(): 1}
        if text in arrows:
            page = data.get("page", 0) + arrows[text]
            if 0 <= page < kb.pages(step, data):
                await state.update_data(page=page)
            return await prompt(message, state, step)
        choice = kb.language_code(text)
        if not choice:
            return await prompt(message, state, step, "unknown")
        if step == "target" and choice == data.get("source"):
            return await prompt(message, state, step, "same")
    else:
        choice = next(
            (
                code
                for code, name in kb.choices(step, ui, data).items()
                if text in (name.casefold(), code.casefold())
            ),
            None,
        )
        if not choice:
            return await prompt(message, state, step, "invalid")
        if step == "interface":
            return await set_interface(message, state, choice)

    history = {**data.get("history", {}), step: data.get("page", 0)}
    await state.update_data({field_for(step): choice, "history": history, "page": 0})
    flow = kb.FLOWS[data["action"]]
    next_step = flow[flow.index(step) + 1]
    if data.get("pending") and next_step == flow[-1]:
        return next_step
    await prompt(message, state, next_step)


async def reply_text(message, text, markup=None):
    # Nawet 2000 znaków spoza BMP mieści się w limicie Telegrama.
    while len(text) > 2000:
        await message.answer(text[:2000])
        text = text[2000:]
    await message.answer(text, reply_markup=markup)


def result_menu(message, data):
    if message.chat.type == "private":
        return kb.after(data["ui"], data)
    return kb.menu(data["ui"])


async def process(message, data, step, azure, tts, payload):
    ui = data["ui"]
    if step == "read":
        audio = await tts.synthesize(payload.text, data["source"], data["voice"])
        return await message.answer_voice(
            BufferedInputFile(audio, filename="lektura.mp3"),
            reply_markup=result_menu(message, data),
        )
    text = payload.text
    if step == "record":
        stream = await message.bot.download(payload.file_id, timeout=20)
        if stream is None:
            raise InvalidAudio
        with stream:
            wav = await to_wav(stream.read(MAX_BYTES + 1))
        text = await azure.recognize(wav, data["source"])
        transcript = f"{label('transcript', ui)}\n{text}"
        if data["action"] == "listen":
            return await reply_text(message, transcript, result_menu(message, data))
        await reply_text(message, transcript)
    result = await azure.translate(text, data["target"], data.get("source"))
    if data["action"] in kb.TEXT_TRANSLATIONS and result.detected in kb.LANGUAGES:
        data["detected"] = result.detected
    translated = f"{label('translation', ui)}\n{result.text}"
    if data["action"] not in kb.SPOKEN_TRANSLATIONS:
        return await reply_text(message, translated, result_menu(message, data))
    await reply_text(message, translated)
    if len(result.text) > MAX_TEXT:
        return await message.answer(
            label("too_long", ui), reply_markup=result_menu(message, data)
        )
    audio = await tts.synthesize(result.text, data["target"], data["voice"])
    await message.answer_voice(
        BufferedInputFile(audio, filename="tlumaczenie.mp3"),
        reply_markup=result_menu(message, data),
    )


def valid_clip(payload):
    return (
        payload.file_id and payload.seconds <= MAX_SECONDS and payload.size <= MAX_BYTES
    )


async def run_input(message, state, data, step, azure, tts, payload, limit):
    ui = data["ui"]
    if step == "record" and not valid_clip(payload):
        return await prompt(message, state, step, "bad_audio")
    if step != "record" and not (payload.text or "").strip():
        return await prompt(message, state, step, "bad_text")
    if step == "read" and len(payload.text) > MAX_TEXT:
        return await prompt(message, state, step)
    if not limit.allow(message.from_user.id):
        return await prompt(message, state, step, "rate")
    try:
        await process(message, data, step, azure, tts, payload)
    except InvalidAudio:
        return await prompt(message, state, step, "bad_audio")
    except NoSpeech:
        return await prompt(message, state, step, "silence")
    except (ServiceError, ClientError, OSError, ValueError, TelegramAPIError) as error:
        logger.warning("Błąd usługi %s (%s)", step, type(error).__name__)
        await message.answer(label("error", ui), reply_markup=kb.menu(ui))
        return await reset(state, ui)
    await reset(state, ui)
    if message.chat.type == "private":
        last = route(data)
        if data.get("detected"):
            last["detected"] = data["detected"]
        await state.update_data(last=last)


async def open_route(message, state, ui, item, hd):
    data = {"ui": ui, "hd": hd, **route(item)}
    step = kb.FLOWS[data["action"]][-1]
    if "voice" in data and data["voice"] not in kb.choices("voice", ui, data):
        data.pop("voice")
        step = "voice"
    await state.set_data(data)
    await prompt(message, state, step)


async def reverse(message, state, ui, item, hd):
    data = {
        "ui": ui,
        "hd": hd,
        "action": item["action"],
        "source": item["target"],
        "target": item.get("source") or item["detected"],
    }
    await state.set_data(data)
    step = (
        "voice"
        if data["action"] in kb.SPOKEN_TRANSLATIONS
        else kb.FLOWS[data["action"]][-1]
    )
    await prompt(message, state, step)


async def direct(message, state, ui, hd, payload):
    await reset(state, ui)
    if payload.file_id and not valid_clip(payload):
        return await message.answer(label("bad_audio", ui), reply_markup=kb.menu(ui))
    if not payload.file_id and not (payload.text or "").strip():
        return await message.answer(label("welcome", ui), reply_markup=kb.menu(ui))
    await state.set_data({"ui": ui, "hd": hd, "pending": Pending(payload)})
    if payload.file_id:
        await state.set_state(Dialog.incoming)
        return await message.answer(
            label("received", ui) + "\n" + label("pending", ui),
            reply_markup=kb.incoming_audio(ui),
        )
    await state.update_data(action="translate")
    await prompt(message, state, "target")


def create_router(favorites: Favorites | None = None):
    router = Router()
    limit = RateLimit()
    store = favorites or Favorites()

    async def favorites_menu(message, state, add=None, remove=None):
        data = await state.get_data()
        ui = data.get("ui", "pl")
        await reset(state, ui)
        if message.chat.type != "private":
            return await message.answer(label("private", ui))
        try:
            items, full = await store.update(
                (message.bot.id, message.from_user.id), add=add, remove=remove
            )
        except sqlite3.Error:
            logger.warning("Brak dostępu do ulubionych.")
            return await message.answer(label("error", ui), reply_markup=kb.menu(ui))
        if add and not full:
            last = {**data["last"], "saved": True}
            await state.update_data(last=last)
            return await message.answer(
                label("saved", ui), reply_markup=kb.after(ui, last)
            )
        if not items:
            return await message.answer(label("empty", ui), reply_markup=kb.menu(ui))
        await state.set_state(Dialog.favorites)
        await state.update_data(items=items)
        await message.answer(
            label("full" if full else "pick", ui),
            reply_markup=kb.favorite_rows(items, ui),
        )

    async def show_favorites(message: Message, state: FSMContext):
        await favorites_menu(message, state)

    async def home(message: Message, state: FSMContext):
        ui = (await state.get_data()).get("ui", "pl")
        await reset(state, ui)
        await message.answer(label("welcome", ui), reply_markup=kb.menu(ui))

    router.message.register(show_favorites, Command("favorites", ignore_case=True))
    router.message.register(
        show_favorites,
        StateFilter(None),
        F.text.in_({label("favorites", ui) for ui in kb.INTERFACES}),
    )
    router.message.register(
        home, F.text.in_({label("home", ui) for ui in kb.INTERFACES})
    )
    router.message.register(navigation, Command(*ACTIONS, ignore_case=True))
    router.message.register(navigation, StateFilter(None), F.text.in_(set(BUTTONS)))
    router.message.register(
        navigation, F.text.in_({label("cancel", ui) for ui in kb.INTERFACES})
    )
    router.message.register(back, Command("back", ignore_case=True))
    router.message.register(
        back, F.text.in_({label("back", ui) for ui in kb.INTERFACES})
    )
    router.callback_query.register(
        legacy_interface, F.data.in_({"language_" + k for k in kb.INTERFACES})
    )

    @router.message()
    async def receive(
        message: Message, state: FSMContext, azure: Azure, tts: TextToSpeech
    ):
        data = await state.get_data()
        ui = data.get("ui", "pl")
        current = await state.get_state()
        text = message.text or ""
        hd = tts.settings.enable_hd
        if not current:
            if message.chat.type != "private":
                return
            if text.startswith("/"):
                return await home(message, state)
            last = data.get("last")
            payload = Input.from_message(message)
            if last:
                if text == label("save", ui):
                    return await favorites_menu(message, state, add=route(last))
                if text == kb.again(last):
                    return await open_route(message, state, ui, last, hd)
                if text == label("swap", ui) and kb.reversible(last):
                    return await reverse(message, state, ui, last, hd)
                step = kb.FLOWS[last["action"]][-1]
                if (step == "record" and payload.file_id) or (
                    step != "record" and text.strip()
                ):
                    data = {"ui": ui, "hd": hd, **route(last)}
                    await state.set_data(data)
                    return await run_input(
                        message, state, data, step, azure, tts, payload, limit
                    )
            return await direct(message, state, ui, hd, payload)

        step = current.split(":")[-1]
        if step == "favorites":
            items = data["items"]
            for i, item in enumerate(items, 1):
                if text == kb.summary(item):
                    return await open_route(message, state, ui, item, hd)
                if text == f"✕ {i}":
                    return await favorites_menu(message, state, remove=item)
            return await message.answer(
                label("pick", ui), reply_markup=kb.favorite_rows(items, ui)
            )

        if step == "incoming":
            action = BUTTONS.get(text)
            if action not in ("listen", "audio", "dub"):
                return await message.answer(
                    label("received", ui), reply_markup=kb.incoming_audio(ui)
                )
            await state.update_data(action=action)
            return await prompt(message, state, "source")

        if text.startswith("/"):
            return await prompt(message, state, step, "invalid")
        if (
            text == label("swap", ui)
            and not data.get("pending")
            and kb.reversible(data)
        ):
            return await reverse(message, state, ui, data, hd)
        if step == "voice" and (message.text or "").startswith(kb.PREVIEW):
            name = message.text.removeprefix(kb.PREVIEW)
            if name not in kb.choices(step, ui, data):
                return await prompt(message, state, step, "invalid")
            if not limit.allow(message.from_user.id):
                return await prompt(message, state, step, "rate")
            language = data.get("target") or data["source"]
            try:
                sample = await tts.preview(language, name)
                return await message.answer_voice(
                    BufferedInputFile(sample, filename="preview.mp3"),
                    caption=f"{name}\n{kb.instruction(step, ui, data)}",
                    reply_markup=kb.options(step, ui, data),
                )
            except (ServiceError, OSError, ValueError, TelegramAPIError):
                return await prompt(message, state, step, "voice_error")
        if step not in ("send", "read", "record"):
            step = await select(message, state, step, data)
            if step not in ("send", "read", "record"):
                return
            data = await state.get_data()
            payload = data.pop("pending").take()
            await state.set_data(data)
            if payload is None:
                return await prompt(message, state, step, "expired")
        else:
            payload = Input.from_message(message)
        return await run_input(message, state, data, step, azure, tts, payload, limit)

    return router
