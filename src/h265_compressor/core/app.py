"""The program behind the window: the list of films, the queue and the settings.

Everything here can be called from any thread. Whoever shows it (the web
page) asks `changes` what is new since the last time and waits there until
something happens.
"""
from __future__ import annotations

import collections
import dataclasses
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from h265_compressor.core import engine as engines
from h265_compressor.core import fetch, media, plan, quality, swap
from h265_compressor.core.analysis import Analysis
from h265_compressor.core.commands import Encoder
from h265_compressor.core.engine import Engine, Options
from h265_compressor.core.media import Media
from h265_compressor.core.plan import Rules
from h265_compressor.core.process import Control, Stopped, ToolFailed
from h265_compressor.core.tools import Found
from h265_compressor.i18n import LANGUAGES, plural, set_language, tr

CPU_PRESETS = ("fast", "medium", "slow", "slower")
GPU_PRESETS = ("p5", "p6", "p7")
DEFAULTS = {
    "folders": [], "recursive": True,
    "mode": "cpu", "cpu_preset": "slow", "gpu_preset": "p7",
    "level": "transparent", "min_saving": 20,
    "keep": "trash", "backup_folder": "",
    # Not "skip_hevc": earlier versions saved that one as no without being asked.
    "skip_source_hevc": True, "skip_hdr": True, "low_priority": True,
    "language": "en",
}
_PROBES_AT_ONCE = 4


@dataclass
class Item:
    """A film of the list, with what is known and what was done to it."""
    id: int
    path: Path
    size: int
    mtime: int
    film: Media | None = None
    state: str = "new"  # new, ready, skip, queued, working, done or failed
    text: str = ""
    reason: str = ""
    note: str = ""  # what the new file would not carry
    saving: float | None = None  # promised by a measure, or real once done
    quality: float | None = None
    vmaf: float | None = None
    low: float | None = None  # what the worst frames of the measured pieces scored
    tries: tuple = ()  # each number measuring tried: (number, margin, saving it would give)
    by: str = ""  # who measured: "x265/slow", "nvenc/p7"
    after: int | None = None
    version: int = 0

    def to_json(self) -> dict:
        film, picture = self.film, self.film.picture if self.film else None
        return {
            "id": self.id, "path": str(self.path), "name": self.path.name,
            "folder": str(self.path.parent), "size": self.size, "state": self.state,
            "text": self.text, "reason": self.reason, "note": self.note, "saving": self.saving,
            "quality": self.quality, "vmaf": self.vmaf, "low": self.low, "after": self.after,
            "tries": [{"quality": number, "margin": margin, "saving": saving}
                      for number, margin, saving in self.tries],
            "by": self.by,
            "codec": picture.codec if picture else "", "width": picture.width if picture else 0,
            "height": picture.height if picture else 0, "depth": picture.depth if picture else 0,
            "light": picture.light if picture else "",
            "bitrate": film.video_bit_rate if film else 0,
            "duration": film.duration if film else 0,
            "audio": film.count("audio") if film else 0,
            "subs": film.count("subtitle") if film else 0,
        }


class App:
    def __init__(self, store, tools, trash, control: Control | None = None,
                 found: Found | None = None, free=None, finder=None, fetcher=None):
        self.store = store
        self.tools = tools
        self.control = control or Control()
        self.found = found or Found()
        # Looks for ffmpeg again; called when scanning without a usable one, so
        # one put in place after the program started is found without restarting.
        self._finder = finder
        # Downloads ffmpeg, telling how far it has got: fetcher(told(done, total)).
        self._fetcher = fetcher
        self._fetch: dict | None = None  # how the download goes, while there is one to tell
        self.engine = Engine(tools, store, trash, free)
        self._lock = threading.RLock()
        self._changed = threading.Condition(self._lock)
        self._version = 0
        self._generation = 0
        self._items: dict[int, Item] = {}
        self._order: list[int] = []
        self._next_id = 1
        self._queue: collections.deque = collections.deque()
        self._scanning = False
        self._working = False
        self._stop_after = False
        self._closed = False
        self._live: dict | None = None
        self._note = ""
        self._settings = _clean(store.settings(), dict(DEFAULTS))
        self._apply_settings()
        self._worker = threading.Thread(target=self._work, name="worker", daemon=True)
        self._worker.start()

    # Settings

    def settings(self) -> dict:
        with self._lock:
            return dict(self._settings)

    def change_settings(self, changes: dict) -> dict:
        with self._lock:
            self._settings = _clean(changes, self._settings)
            self.store.save_settings(self._settings)
            self._apply_settings()
            for item in self._items.values():
                if item.state in ("ready", "skip") and item.film is not None:
                    self._judge(item)
            self._bump()
            return dict(self._settings)

    def options(self) -> Options:
        """The settings, as the engine takes them."""
        with self._lock:
            told = self._settings
            card = told["mode"] == "gpu" and self.found.nvenc
            return Options(
                encoder=Encoder("nvenc", told["gpu_preset"]) if card
                else Encoder("x265", told["cpu_preset"]),
                level=told["level"], min_saving=told["min_saving"] / 100, keep=told["keep"],
                backup_folder=Path(told["backup_folder"]) if told["backup_folder"] else None,
                rules=Rules(skip_hevc=told["skip_source_hevc"], skip_hdr=told["skip_hdr"]))

    # The list of films

    def scan(self, folders: list[str], recursive: bool = True) -> None:
        """Look for films in these folders. Returns at once; the list fills as it goes."""
        with self._lock:
            if self._scanning:
                return
            if self._working or self._queue:
                self._note = tr("Finish or stop the queue before scanning again")
                self._bump()
                return
            self._scanning = True
            self._note = ""
            self._generation += 1
            self._items.clear()
            self._order.clear()
            self._settings = _clean({"folders": list(folders), "recursive": bool(recursive)},
                                    self._settings)
            self.store.save_settings(self._settings)
            self._bump()
        threading.Thread(target=self._scan, args=(list(folders), bool(recursive)),
                         name="scan", daemon=True).start()

    def _look_for_ffmpeg(self) -> None:
        """Look for ffmpeg again and use what turns up from now on."""
        if self._finder is None:
            return
        found = self._finder()
        with self._lock:
            self.found = found
            if found.ffmpeg and found.ffprobe:
                self.tools.ffmpeg, self.tools.ffprobe = found.ffmpeg, found.ffprobe
            self._bump()

    def fetch_ffmpeg(self) -> None:
        """Download ffmpeg, when there is none that works. Returns at once; when it
        is in place, the folders chosen are scanned."""
        with self._lock:
            if self._fetcher is None or self.found.usable \
                    or (self._fetch is not None and self._fetch["running"]):
                return
            self._fetch = {"running": True, "done": 0, "total": 0, "error": ""}
            self._bump()
        threading.Thread(target=self._fetch_ffmpeg, name="fetch", daemon=True).start()

    def _fetch_ffmpeg(self) -> None:
        def told(done: int, total: int) -> None:
            with self._lock:
                self._fetch.update(done=done, total=total)
                self._bump()

        try:
            self._fetcher(told)
        except Exception as error:  # noqa: BLE001 - whatever it was, the page must hear of it
            with self._lock:
                self._fetch = {"running": False, "done": 0, "total": 0,
                               "error": tr("ffmpeg could not be downloaded ({why}).",
                                           why=str(error) or type(error).__name__)}
                self._bump()
            return
        self._look_for_ffmpeg()
        with self._lock:
            if not self.found.usable:
                self._fetch = {"running": False, "done": 0, "total": 0,
                               "error": tr("ffmpeg was downloaded, but it does not work on this "
                                           "computer.")}
                self._bump()
                return
            self._fetch = None
            # Under the same lock, so the program never looks idle in between.
            if self._settings["folders"] and not (self._working or self._queue):
                self.scan(self._settings["folders"], self._settings["recursive"])
            self._bump()

    def _scan(self, folders: list[str], recursive: bool) -> None:
        try:
            if not self.found.usable:
                self._look_for_ffmpeg()
            if not self.found.readable:
                # Without ffprobe no film can be read: the page tells what is wrong
                # with ffmpeg, rather than every file saying it could not be read.
                return
            found: list[Path] = []
            notes: list[str] = []
            for folder in folders:
                if not Path(folder).is_dir():
                    notes.append(tr("The folder {folder} does not exist", folder=folder))
                    continue
                found += _videos(Path(folder), recursive)
            found = _once(found)
            vault = self.options().backup_folder
            kept = [path for path in found if vault is not None and _inside(path, vault)]
            if kept:
                # An original kept there is not a film to compress: its own
                # film would then be undone with a compressed "original".
                found = [path for path in found if not _inside(path, vault)]
                notes.append(plural(len(kept), "{count} original kept in {folder} is not shown",
                                    "{count} originals kept in {folder} are not shown",
                                    folder=vault))
            sorted_out = swap.sort_out(found)
            films = list(sorted_out.films)
            for aside, name in sorted_out.stranded:
                if swap.recover(aside, name):
                    films.append(name)
                    notes.append(tr("An exchange of files was left half done and “{name}” was "
                                    "without its name: it has been given back", name=name.name))
                else:
                    films.append(aside)
            scraps = sorted_out.scraps
            if scraps:
                notes.append(plural(len(scraps), "An interrupted session left {count} half-made "
                                    "file you can delete: {first}",
                                    "An interrupted session left {count} half-made files you "
                                    "can delete: {first} and others", first=scraps[0]))
            with self._lock:
                self._note = " · ".join(notes)
            films.sort(key=lambda path: (str(path.parent).lower(), path.name.lower()))
            dated = []
            for path in films:  # a slow disk is asked without holding everybody up
                try:
                    dated.append((path, path.stat()))
                except OSError:
                    continue
            items = []
            with self._lock:
                for path, told in dated:
                    item = Item(self._next_id, path, told.st_size, told.st_mtime_ns)
                    self._next_id += 1
                    self._items[item.id] = item
                    self._order.append(item.id)
                    items.append(item)
                    self._touch(item)
                self._bump()
            with ThreadPoolExecutor(_PROBES_AT_ONCE) as pool:
                list(pool.map(self._look, items))
        finally:
            with self._lock:
                self._scanning = False
                self._bump()

    def _look(self, item: Item) -> None:
        """Learn what a film is, from memory or from ffprobe, and judge it."""
        if self._closed:
            return
        film = self.store.media(item.path, item.size, item.mtime)
        if film is None:
            try:
                film = dataclasses.replace(self.tools.probe(item.path), path=item.path,
                                           size=item.size)
            except (media.Unreadable, OSError):
                with self._lock:
                    item.state, item.text, item.reason = "failed", \
                        tr("The file could not be read"), "unreadable"
                    self._touch(item)
                return
            self.store.keep_media(film, item.mtime)
        with self._lock:
            item.film = film
            self._judge(item)

    def _judge(self, item: Item) -> None:
        """Set what can be done with a film from the rules and from what was measured."""
        options = self.options()
        verdict = plan.judge(item.film, options.rules)
        item.saving = item.quality = item.vmaf = item.low = None
        item.tries, item.by = (), ""
        item.note = " · ".join(verdict.notes)
        if not verdict.go:
            item.state, item.text, item.reason = "skip", verdict.text, verdict.reason
        else:
            item.state, item.text, item.reason = "ready", "", ""
            encoder = engines.encoder_for(item.film, options)
            found = self.store.analysis(item.path, item.size, item.mtime,
                                        engines.key_of(encoder, options))
            if found is not None:
                self._show(item, found)
        self._touch(item)

    def _show(self, item: Item, found: Analysis) -> None:
        """Put on a film what measuring it gave."""
        item.saving = found.saving
        self._show_tries(item, found)
        if found.quality is None:
            item.state, item.text, item.reason = "skip", engines.why_not(found), found.why
            return
        item.state, item.reason = "ready", ""
        item.quality = found.quality
        item.vmaf = found.score.mean if found.score else None
        item.low = found.score.low if found.score else None
        item.text = tr("Expected saving {saving:.0%}", saving=found.saving)

    def _show_tries(self, item: Item, found: Analysis) -> None:
        """Put on a film who measured it and every number that was tried, the
        lowest first, each with the share of the whole file it would save."""
        encoder = engines.encoder_for(item.film, self.options())
        item.by = f"{encoder.kind}/{encoder.preset}"
        share = item.film.video_share
        item.tries = tuple(sorted((probe.quality, round(probe.margin, 3),
                                   round(share * (1 - probe.ratio), 4))
                                  for probe in found.tries))

    # The queue

    def enqueue(self, ids: list[int], action: str = "compress") -> None:
        """Queue films to be compressed, or only measured ("measure")."""
        with self._lock:
            for number in ids:
                item = self._items.get(number)
                if item is not None and item.state == "ready":
                    item.state = "queued"
                    self._queue.append((number, action))
                    self._touch(item)
            self._bump()

    def dequeue(self, ids: list[int]) -> None:
        with self._lock:
            leaving = {number for number in ids
                       if number in self._items and self._items[number].state == "queued"}
            self._queue = collections.deque(
                entry for entry in self._queue if entry[0] not in leaving)
            for number in leaving:
                self._release(self._items[number])
            self._bump()

    def pause(self) -> None:
        self.control.pause()
        with self._lock:
            self._bump()

    def resume(self) -> None:
        self.control.resume()
        with self._lock:
            self._bump()

    def stop(self, now: bool = True) -> None:
        """Empty the queue. `now` also ends the film being worked on, which is
        left as it was; otherwise that film is finished first."""
        with self._lock:
            if not self._working:
                self._empty_queue()
            elif now:
                self.control.stop()
            else:
                self._stop_after = True
            self._bump()
        self.control.resume()

    def _work(self) -> None:
        while True:
            with self._lock:
                while not self._queue and not self._closed:
                    self._changed.wait()
                if self._closed:
                    return
                number, action = self._queue.popleft()
                item = self._items.get(number)
                if item is None or item.state != "queued":
                    continue
                item.state = "working"
                self._working = True
                self._touch(item)
            try:
                self._do(item, action)
            except Stopped:
                with self._lock:
                    self._release(item)
                    self._empty_queue()
            except ToolFailed as error:
                said = error.said.strip().splitlines()
                self._fail(item, tr("ffmpeg failed: {said}",
                                    said=said[-1] if said else error.code), "tool")
            except Exception as error:  # noqa: BLE001 - one film must not end the queue
                self._fail(item, tr("Unexpected error: {error}", error=error), "error")
            finally:
                with self._lock:
                    # A stop that came when no tool was running any more (the
                    # files were being exchanged) ended nothing, but it was asked.
                    stopped = self.control.stopped
                    self.control.clear()
                    self._working = False
                    self._live = None
                    if self._stop_after or stopped:
                        self._stop_after = False
                        self._empty_queue()
                    self._touch(item)

    def _do(self, item: Item, action: str) -> None:
        options = self.options()

        def tell(stage: str, done: float, text: str) -> None:
            with self._lock:
                since = self._live["since"] if self._live and self._live["stage"] == stage \
                    else time.time()
                self._live = {"id": item.id, "stage": stage, "done": round(done, 4),
                              "text": text, "since": since}
                self._bump()

        if action == "measure":
            found = self.engine.measure(item.film, item.mtime, options, tell)
            with self._lock:
                if found is None:
                    self._judge(item)
                else:
                    self._show(item, found)
            return
        result = self.engine.compress(item.film, item.mtime, options, tell)
        new = self._read_new(result.final) if result.state == "done" else None
        measured = None if result.state == "done" else self.store.analysis(
            item.path, item.size, item.mtime,
            engines.key_of(engines.encoder_for(item.film, options), options))
        with self._lock:
            if measured is not None:
                self._show_tries(item, measured)
            item.text, item.reason = result.text, result.reason
            item.quality = result.quality
            item.vmaf = result.score.mean if result.score else None
            if result.state == "done":
                item.state, item.path, item.after = "done", result.final, result.after
                item.saving = 1 - result.after / result.before
                item.film = new or item.film
            elif result.state == "skipped":
                item.state = "skip"
            else:
                item.state = "failed"

    def _read_new(self, path: Path) -> Media | None:
        """What the new file is, remembered so the next scan need not ask."""
        try:
            told = path.stat()
            film = dataclasses.replace(self.tools.probe(path), path=path, size=told.st_size)
            self.store.keep_media(film, told.st_mtime_ns)
        except (media.Unreadable, OSError):
            return None
        return film

    def _fail(self, item: Item, text: str, reason: str) -> None:
        with self._lock:
            item.state, item.text, item.reason = "failed", text, reason

    def _release(self, item: Item) -> None:
        """A film leaves the queue: it is again what it was before entering."""
        self._judge(item)

    def _empty_queue(self) -> None:
        while self._queue:
            number, _action = self._queue.popleft()
            if number in self._items and self._items[number].state == "queued":
                self._release(self._items[number])

    # What is shown

    def changes(self, since: int = 0, generation: int = 0, timeout: float = 0) -> dict:
        """The films that changed after version `since`, and how things stand.

        With a `timeout`, waits that long for something to change. A new scan
        starts a new generation: then every film is told.
        """
        with self._lock:
            if timeout > 0:
                self._changed.wait_for(
                    lambda: self._version > since or self._generation != generation
                    or self._closed, timeout)
            fresh = generation != self._generation
            return {
                "version": self._version, "generation": self._generation,
                "items": [self._items[number].to_json() for number in self._order
                          if fresh or self._items[number].version > since],
                "status": {
                    "scanning": self._scanning, "running": self._working or bool(self._queue),
                    "paused": self.control.paused, "stopping": self._stop_after,
                    "queue": len(self._queue), "waiting": [number for number, _ in self._queue],
                    "live": dict(self._live) if self._live else None,
                    "note": self._note, "tools": dataclasses.asdict(self.found),
                    "usable": self.found.usable, "problem": self.found.problem,
                    "fetch": dict(self._fetch) if self._fetch else None,
                    "fetch_size": fetch.BUILD.size if self._fetcher is not None else 0,
                },
            }

    def history(self) -> list[dict]:
        entries = self.store.history()
        for entry in entries:
            entry["can_undo"] = bool(entry.get("backup")) and not entry.get("undone") \
                and Path(entry["backup"]).exists()
        return entries

    def undo(self, number: int) -> str:
        """Put back the original of an entry of the history. Gives something
        the person should know, if there is anything."""
        entry = self.store.entry(number)
        note = self.engine.undo(number)
        names = {_key(entry["final"]), _key(entry["source"])}
        with self._lock:
            mine = [item for item in self._items.values()
                    if _key(item.path) in names and item.state not in ("queued", "working")]
            for item in mine:
                item.path = Path(entry["source"])
                item.after = None
        for item in mine:
            self._read_again(item)
        with self._lock:
            self._bump()
        return note

    def _read_again(self, item: Item) -> None:
        """Look again at a film whose file is no longer the one that was read."""
        try:
            told = item.path.stat()
        except OSError:
            return
        with self._lock:
            item.size, item.mtime = told.st_size, told.st_mtime_ns
        self._look(item)

    @property
    def busy(self) -> bool:
        """Whether something is being scanned, worked on or waiting its turn."""
        with self._lock:
            return self._scanning or self._working or bool(self._queue) or self._fetching

    @property
    def _fetching(self) -> bool:
        return self._fetch is not None and self._fetch["running"]

    def wait_idle(self, timeout: float = 10) -> bool:
        """Wait until nothing is being scanned, worked on nor downloaded."""
        with self._lock:
            return self._changed.wait_for(lambda: not self.busy, timeout)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._queue.clear()
            self._changed.notify_all()
        self.control.stop()
        self._worker.join(10)

    def _apply_settings(self) -> None:
        self.tools.low_priority = self._settings["low_priority"]
        set_language(self._settings["language"])

    def _touch(self, item: Item) -> None:
        self._version += 1
        item.version = self._version
        self._changed.notify_all()

    def _bump(self) -> None:
        self._version += 1
        self._changed.notify_all()


def _videos(folder: Path, recursive: bool) -> list[Path]:
    """The files of a folder with a video extension."""
    found = []
    for base, folders, names in os.walk(folder):
        if not recursive:
            folders.clear()
        found += [Path(base) / name for name in names
                  if Path(name).suffix.lower() in media.SUFFIXES + (swap.TEMP_SUFFIX,)]
    return found


def _key(path) -> str:
    """A path as Windows compares them: however its letters and bars were written."""
    return os.path.normcase(os.path.abspath(path))


def _once(paths: list[Path]) -> list[Path]:
    """The same files, each only once: a folder and one inside it can both be scanned."""
    seen: set[str] = set()
    return [path for path in paths if _key(path) not in seen and not seen.add(_key(path))]


def _inside(path: Path, folder: Path) -> bool:
    return _key(path).startswith(_key(folder).rstrip("\\/") + os.sep)


def _clean(changes: dict, base: dict) -> dict:
    """`base` with the changes that make sense; the others are left out."""
    told = dict(base)
    choices = {"mode": ("cpu", "gpu"), "cpu_preset": CPU_PRESETS, "gpu_preset": GPU_PRESETS,
               "level": tuple(quality.TARGETS), "keep": swap.KEEPING, "language": LANGUAGES}
    for name, value in (changes or {}).items():
        if name in choices:
            if value in choices[name]:
                told[name] = value
        elif name in ("recursive", "skip_source_hevc", "skip_hdr", "low_priority"):
            if isinstance(value, bool):
                told[name] = value
        elif name == "min_saving":
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                told[name] = int(min(90, max(0, value)))
        elif name == "backup_folder":
            if isinstance(value, str):
                told[name] = value.strip()
        elif name == "folders":
            if isinstance(value, list) and all(isinstance(one, str) for one in value):
                told[name] = [one for one in value if one.strip()]
    if told["keep"] == "folder" and not told["backup_folder"]:
        told["keep"] = base["keep"] if base["keep"] != "folder" else "trash"
    return told
