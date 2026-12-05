"""Everything that happens to one film, from "is it worth it" to "it is replaced".

The order never changes: measure on pieces, encode beside the original, check
the new file against the original (tracks, frames, score of the whole film),
and only then exchange them. Whatever goes wrong before the exchange leaves
the original as it was and removes what was half made.
"""
from __future__ import annotations

import dataclasses
import math
import shutil
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from h265_compressor.core import analysis, plan, quality, swap, verify
from h265_compressor.core.analysis import Analysis
from h265_compressor.core.commands import Encoder
from h265_compressor.core.media import Media
from h265_compressor.core.plan import Rules
from h265_compressor.core.process import Stopped, ToolFailed
from h265_compressor.core.quality import Score
from h265_compressor.core.swap import SwapError
from h265_compressor.i18n import tr

# A new file must be at least this much smaller to be worth exchanging.
_LEAST_GAIN = 0.05
# Score won, more or less, by each point the quality number goes down.
_GAIN_PER_POINT = 0.4

Tell = Callable[[str, float, str], None]


@dataclass(frozen=True)
class Options:
    encoder: Encoder = Encoder()
    level: str = "transparent"  # one of quality.TARGETS
    min_saving: float = 0.20  # the part of the file that must be saved to bother
    keep: str = "trash"  # what happens to the original: see swap.KEEPING
    backup_folder: Path | None = None
    rules: Rules = field(default_factory=Rules)
    check_every: int = 5  # the finished film is scored one frame of each so many


@dataclass(frozen=True)
class Result:
    state: str  # "done", "skipped" or "failed"
    text: str = ""  # for the person
    reason: str = ""  # for the program
    before: int = 0
    after: int = 0
    quality: float | None = None
    score: Score | None = None
    final: Path | None = None
    backup: Path | None = None
    entry: int | None = None  # its number in the history


class Engine:
    def __init__(self, tools, store, trash: Callable[[Path], None],
                 free: Callable[[Path], int] | None = None):
        self.tools = tools
        self.store = store
        self.trash = trash
        self.free = free or (lambda folder: shutil.disk_usage(folder).free)

    def measure(self, film: Media, mtime: int, options: Options,
                tell: Tell | None = None) -> Analysis | None:
        """Which quality number the film needs and what it would save.

        None when the rules leave the film alone. What is found is remembered,
        so the same file is never measured twice the same way.
        """
        if not plan.judge(film, options.rules).go:
            return None
        encoder = encoder_for(film, options)
        key = key_of(encoder, options)
        found = self.store.analysis(film.path, film.size, mtime, key)
        if found is None:
            found = analysis.analyse(
                film, encoder, quality.TARGETS[options.level], options.min_saving, self.tools,
                start=self.store.hint(film.path, key),
                tell=(lambda done, text: tell("measure", done, text)) if tell else None)
            self.store.keep_analysis(film.path, film.size, mtime, key, found)
        return found

    def compress(self, film: Media, mtime: int, options: Options,
                 tell: Tell | None = None) -> Result:
        """Make the film smaller if it can be done without it showing."""
        tell = tell or (lambda stage, done, text: None)
        verdict = plan.judge(film, options.rules)
        if not verdict.go:
            return Result("skipped", verdict.text, verdict.reason, film.size)
        another = _another_file(film, mtime, tr("The file changed since the folder was scanned: "
                                                "scan it again"))
        if another:
            return another
        suffix = plan.suffix_for(film)
        final = film.path.with_suffix(suffix)
        if final != film.path and final.exists():
            return Result("failed", tr("A file named {name} already exists", name=final.name),
                          "name_taken", film.size)
        if self.free(film.path.parent) < film.size:
            return Result("failed", tr("There is no free space on the disk for the new file"),
                          "no_space", film.size)
        temp = swap.temp_for(film.path, suffix)
        result = None
        try:
            found = self.measure(film, mtime, options, tell)
            if found.quality is None:
                result = Result("skipped", why_not(found), found.why, film.size)
            else:
                result = self._encode(film, mtime, options, found, temp, suffix, tell)
            return result
        except ToolFailed as error:
            said = error.said.strip().splitlines()
            return Result("failed", tr("ffmpeg failed: {said}",
                                       said=said[-1] if said else error.code), "tool", film.size)
        finally:
            # After a good exchange the file is no longer here; anything else
            # that is still here is half made. Only when the original was left
            # without its name does it stay: beside the original set aside, it
            # is what tells the next scan to give the name back.
            if result is None or result.reason != "stranded":
                swap.discard(temp)

    def undo(self, number: int) -> str:
        """Put back the original of an entry of the history. Gives something
        the person should know, if there is anything."""
        entry = self.store.entry(number)
        if entry is None or entry.get("undone") or not entry.get("backup"):
            raise ValueError(tr("There is no original to restore"))
        final = Path(entry["final"])
        try:
            size = final.stat().st_size
        except OSError:
            size = None  # it is not there: nothing of anybody's is in the way
        if size is not None and entry.get("after") and size != entry["after"]:
            # The person put another file under that name: it is theirs.
            raise ValueError(tr("“{name}” is no longer the file this tool made: it is not "
                                "touched. The original is still in {backup}",
                                name=final.name, backup=entry["backup"]))
        try:
            note = swap.restore(Path(entry["source"]), final,
                                Path(entry["backup"]), self.trash)
        except SwapError as error:
            raise ValueError(str(error)) from None
        self.store.update(number, undone=True)
        return note

    def _encode(self, film: Media, mtime: int, options: Options, found: Analysis, temp: Path,
                suffix: str, tell: Tell) -> Result:
        encoder = encoder_for(film, options)
        target = quality.TARGETS[options.level]
        whole = target.for_the_whole_film()
        number = found.quality
        started = time.time()
        while True:
            mark = plan.mark(encoder.kind, encoder.preset, number, target.mean)
            last = self.tools.encode(
                film, temp, encoder, number, mark,
                lambda told: tell("encode", _part(told.seconds, film.duration),
                                  tr("Encoding · {fps:.0f} fps", fps=told.fps)))
            read = [0]

            def checking(told, total=last.frame if last else 0):
                read[0] = told.frame
                tell("check", _part(told.frame, total), tr("Checking the new file"))

            problems = verify.compare(film, self.tools.probe(temp))
            frames = self.tools.score(temp, film.path, every=options.check_every,
                                      on_progress=checking)
            problems += verify.frames(last.frame if last else 0, last.drop if last else 0,
                                      last.dup if last else 0, read[0])
            if problems:
                return Result("failed", tr("The new file is not faithful to the original: "
                                           "{problems}", problems="; ".join(problems)),
                              "changed", film.size)
            score = quality.pool(frames)
            short = -whole.margin(score)
            if short <= 0:
                break
            swap.discard(temp)
            lower = max(encoder.lowest, number - max(2, math.ceil(short / _GAIN_PER_POINT)))
            if number != found.quality or lower >= number:
                return Result("failed", tr("The whole film scores {mean:.1f} (worst moments "
                                           "{low:.1f}), less than asked: the original is kept",
                                           mean=score.mean, low=score.low),
                              "quality", film.size, quality=number, score=score)
            number = lower
            # The pieces were kinder than the film: the films beside it start lower.
            self.store.keep_analysis(film.path, film.size, mtime, key_of(encoder, options),
                                     dataclasses.replace(found, quality=number))
        after = temp.stat().st_size
        if after > film.size * (1 - min(options.min_saving, _LEAST_GAIN)):
            return Result("skipped", tr("The new file only saved {saving:.0%}: the original "
                                        "is kept", saving=max(0.0, 1 - after / film.size)),
                          "no_gain", film.size, after, number, score)
        another = _another_file(film, mtime, tr("The file changed while it was being encoded: "
                                                "it is left as it is"))
        if another:
            return another
        try:
            done = swap.swap(film.path, temp, suffix, options.keep, self.trash,
                             options.backup_folder)
        except swap.Stranded as error:
            return Result("failed", str(error), "stranded", film.size)
        except SwapError as error:
            return Result("failed", str(error), "swap", film.size)
        note = done.note
        try:
            entry = self.store.add({
                "time": time.time(), "seconds": time.time() - started,
                "source": str(film.path), "final": str(done.final),
                "backup": str(done.backup) if done.backup else None, "keep": options.keep,
                "before": film.size, "after": after,
                "encoder": f"{encoder.kind} {encoder.preset}", "quality": number,
                "vmaf": score.mean, "low": score.low, "note": done.note, "undone": False})
        except sqlite3.Error:
            # The film is replaced and well: only its line of the history is missing.
            entry = None
            note = " · ".join(filter(None, [note, tr("It could not be written in the history")]))
        return Result("done", note, "", film.size, after, number, score, done.final,
                      done.backup, entry)


def encoder_for(film: Media, options: Options) -> Encoder:
    """The encoder asked for, or x265 when the card cannot keep this picture."""
    return options.encoder if options.encoder.takes(film.picture) else Encoder("x265", "slow")


def key_of(encoder: Encoder, options: Options) -> str:
    """Names a way of measuring: what was found one way says nothing of another."""
    return f"{encoder.kind}/{encoder.preset}/{options.level}/{options.min_saving:.2f}"


def why_not(found: Analysis) -> str:
    """Why measuring left a film alone, for the person. Said from the code kept
    with the measure, so it comes out in the language of the day."""
    if found.why == "small_share":
        return tr("The video is a small part of the file: there is nothing to save")
    if found.why == "unreachable":
        return tr("It cannot be made smaller without it showing")
    return tr("It would only save {saving:.0%}: not worth it", saving=max(0.0, found.saving))


def _another_file(film: Media, mtime: int, changed: str) -> Result | None:
    """A failure to give back when the file is no longer the one that was looked at;
    `changed` is what to say if it changed."""
    try:
        told = film.path.stat()
    except OSError:
        return Result("failed", tr("The file is no longer there"), "gone", film.size)
    if told.st_size != film.size or told.st_mtime_ns != mtime:
        return Result("failed", changed, "changed_since", film.size)
    return None


def _part(done: float, total: float) -> float:
    return min(1.0, max(0.0, done / total)) if total > 0 else 0.0
