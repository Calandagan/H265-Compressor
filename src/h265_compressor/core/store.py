"""What the program remembers between one day and the next, in one SQLite file:
what ffprobe told of each film, what was measured, what was done, and the
settings.

A film is known by its path, its size and the date it was last written: if
any of the three changes, nothing remembered about it counts any more.
"""
from __future__ import annotations

import dataclasses
import json
import sqlite3
import threading
from pathlib import Path

from h265_compressor.core import media
from h265_compressor.core.analysis import Analysis
from h265_compressor.core.media import Media
from h265_compressor.core.quality import Score
from h265_compressor.core.search import Probe

_TABLES = """
CREATE TABLE IF NOT EXISTS films (
    path TEXT PRIMARY KEY, size INTEGER, mtime INTEGER, media TEXT);
CREATE TABLE IF NOT EXISTS analyses (
    path TEXT, key TEXT, size INTEGER, mtime INTEGER, folder TEXT, quality REAL, data TEXT,
    PRIMARY KEY (path, key));
CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT);
CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK (id = 1), data TEXT);
"""


class Store:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        with self._lock:
            self._db.executescript(_TABLES)
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # What ffprobe told

    def media(self, path: Path, size: int, mtime: int) -> Media | None:
        row = self._read("SELECT media FROM films WHERE path = ? AND size = ? AND mtime = ?",
                         (str(path), size, mtime))
        try:
            return media.from_dict(json.loads(row[0])) if row else None
        except ValueError:
            return None

    def keep_media(self, film: Media, mtime: int) -> None:
        self._write("INSERT OR REPLACE INTO films VALUES (?, ?, ?, ?)",
                    (str(film.path), film.size, mtime, json.dumps(media.to_dict(film))))

    # What was measured

    def analysis(self, path: Path, size: int, mtime: int, key: str) -> Analysis | None:
        """What measuring this file gave with this way of encoding (`key`)."""
        row = self._read("SELECT data FROM analyses WHERE path = ? AND key = ? AND size = ? "
                         "AND mtime = ?", (str(path), key, size, mtime))
        if not row:
            return None
        try:
            told = json.loads(row[0])
            return Analysis(told["quality"], Score(**told["score"]) if told["score"] else None,
                            told["ratio"], told["saving"], told["why"],
                            tuple(Probe(**probe) for probe in told["tries"]))
        except (KeyError, TypeError, ValueError):
            return None

    def keep_analysis(self, path: Path, size: int, mtime: int, key: str, found: Analysis) -> None:
        self._write("INSERT OR REPLACE INTO analyses VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (str(path), key, size, mtime, str(Path(path).parent), found.quality,
                     json.dumps(dataclasses.asdict(found))))

    def hint(self, path: Path, key: str) -> float | None:
        """The quality number last found for another film of the same folder:
        the episodes of a season nearly always need the same one."""
        row = self._read("SELECT quality FROM analyses WHERE folder = ? AND key = ? "
                         "AND quality IS NOT NULL AND path != ? ORDER BY rowid DESC LIMIT 1",
                         (str(Path(path).parent), key, str(path)))
        return row[0] if row else None

    # What was done

    def add(self, entry: dict) -> int:
        with self._lock:
            number = self._db.execute("INSERT INTO history (data) VALUES (?)",
                                      (json.dumps(entry),)).lastrowid
            self._db.commit()
            return number

    def history(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT id, data FROM history ORDER BY id DESC").fetchall()
        return [{"id": number, **json.loads(data)} for number, data in rows]

    def entry(self, number: int) -> dict | None:
        row = self._read("SELECT data FROM history WHERE id = ?", (number,))
        return {"id": number, **json.loads(row[0])} if row else None

    def update(self, number: int, **changes) -> None:
        with self._lock:
            entry = self.entry(number)
            if entry is not None:
                entry.pop("id")
                entry.update(changes)
                self._write("UPDATE history SET data = ? WHERE id = ?", (json.dumps(entry), number))

    # Settings

    def settings(self) -> dict:
        row = self._read("SELECT data FROM settings WHERE id = 1", ())
        return json.loads(row[0]) if row else {}

    def save_settings(self, settings: dict) -> None:
        self._write("INSERT OR REPLACE INTO settings VALUES (1, ?)", (json.dumps(settings),))

    def _read(self, sql: str, values: tuple):
        with self._lock:
            return self._db.execute(sql, values).fetchone()

    def _write(self, sql: str, values: tuple) -> None:
        with self._lock:
            self._db.execute(sql, values)
            self._db.commit()
