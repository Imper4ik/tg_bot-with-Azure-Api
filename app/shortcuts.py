"""Skróty użytkownika i krótkotrwałe oczekiwanie na wybór języka."""

import asyncio
import sqlite3
import weakref
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

MAX_FAVORITES = 5
PENDING_SECONDS = 300


@dataclass(frozen=True)
class Input:
    text: str | None = None
    file_id: str | None = None
    seconds: int = 0
    size: int = 0

    @classmethod
    def from_message(cls, message):
        clip = message.voice or message.audio
        if clip:
            return cls(
                file_id=clip.file_id, seconds=clip.duration, size=clip.file_size or 0
            )
        return cls(text=message.text)


class Pending:
    """Tylko w MemoryStorage. Usuń treść nawet gdy użytkownik nie wróci."""

    def __init__(self, value: Input):
        self.value = value
        self.timer = asyncio.get_running_loop().call_later(
            PENDING_SECONDS, self._expire, weakref.ref(self)
        )

    @staticmethod
    def _expire(ref):
        pending = ref()
        if pending is not None:
            pending.value = None

    def take(self):
        self.timer.cancel()
        value, self.value = self.value, None
        return value


def route(data):
    return {k: data[k] for k in ("action", "source", "target", "voice") if data.get(k)}


class Favorites:
    """Zapisuj wyłącznie jawnie wybrane ustawienia, nigdy treść wiadomości."""

    def __init__(self, path: Path | None = None):
        self.path = path
        self.lock = Lock()
        self.memory = {}

    def _access(self, owner, add=None, remove=None):
        with self.lock:
            if self.path is None:
                rows = self.memory.get(owner, [])
                result, full = self._change(rows, add, remove)
                self.memory[owner] = result
                return result, full
            with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
                db.execute("""CREATE TABLE IF NOT EXISTS favorites (
                    bot INTEGER NOT NULL, user INTEGER NOT NULL, action TEXT NOT NULL,
                    source TEXT, target TEXT, voice TEXT
                )""")
                db.execute(
                    "CREATE INDEX IF NOT EXISTS by_owner ON favorites (bot,user)"
                )
                db.execute("BEGIN IMMEDIATE" if add or remove else "BEGIN")
                db.row_factory = sqlite3.Row
                rows = [
                    route(row)
                    for row in map(
                        dict,
                        db.execute(
                            "SELECT action,source,target,voice FROM favorites WHERE bot=? AND user=? ORDER BY rowid",
                            owner,
                        ),
                    )
                ]
                result, full = self._change(rows, add, remove)
                if result != rows:
                    db.execute("DELETE FROM favorites WHERE bot=? AND user=?", owner)
                    db.executemany(
                        "INSERT INTO favorites (bot,user,action,source,target,voice) VALUES (?,?,?,?,?,?)",
                        [
                            (
                                *owner,
                                r["action"],
                                r.get("source"),
                                r.get("target"),
                                r.get("voice"),
                            )
                            for r in result
                        ],
                    )
                return result, full

    @staticmethod
    def _change(rows, add, remove):
        if add and add not in rows:
            if len(rows) >= MAX_FAVORITES:
                return rows, True
            return [*rows, route(add)], False
        if remove:
            return [r for r in rows if r != remove], False
        return rows, False

    async def update(self, owner, *, add=None, remove=None):
        return await asyncio.to_thread(self._access, owner, add, remove)
