"""Measure a film before encoding it: which quality number it needs and how
much smaller it would get.

A few pieces of the picture are copied as they are, encoded with different
quality numbers and scored against themselves. That takes minutes and tells
what would otherwise be known only after hours of encoding.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from h265_compressor.core import quality
from h265_compressor.core.commands import Encoder
from h265_compressor.core.media import Media
from h265_compressor.core.quality import Score, Target
from h265_compressor.core.search import Probe, search
from h265_compressor.i18n import tr

PIECE_SECONDS = 10.0
_SECONDS_PER_PIECE = 360.0  # one piece for every six minutes of film
_FEWEST, _MOST = 3, 8
_EXPECTED_TRIES = 4


@dataclass(frozen=True)
class Analysis:
    quality: float | None  # the number to encode with; None when it is not worth it
    score: Score | None = None  # what the pieces scored with that number
    ratio: float = 1.0  # size of the new picture against the old, on the pieces
    saving: float = 0.0  # the part of the whole file that would be saved
    why: str = ""  # why not: "small_share", "too_big" or "unreachable"
    tries: tuple = ()


def piece_starts(duration: float, seconds: float = PIECE_SECONDS) -> list[float]:
    """Where the pieces of a film start: spread evenly, away from both ends."""
    if duration <= seconds:
        return [0.0]
    wanted = min(_MOST, max(_FEWEST, math.ceil(duration / _SECONDS_PER_PIECE)))
    count = min(wanted, max(1, int(duration // (3 * seconds))))
    return [duration * (0.05 + 0.9 * (n + 0.5) / count) - seconds / 2 for n in range(count)]


def analyse(film: Media, encoder: Encoder, target: Target, min_saving: float, tools,
            start: float | None = None, tell: Callable[[float, str], None] | None = None,
            seconds: float = PIECE_SECONDS) -> Analysis:
    """Find the quality number for a film and the saving it promises.

    `tools` cuts, encodes and scores; its `work` folder holds the pieces while
    they are needed. `tell` hears how far the measuring is, from 0 to 1.
    """
    share = film.video_share
    if share <= min_saving:
        return Analysis(None, why="small_share")
    worth = 1 - min_saving / share  # a new picture bigger than this saves too little
    tell = tell or (lambda done, text: None)
    name = "CQ" if encoder.kind == "nvenc" else "CRF"
    work = Path(tools.work)
    starts = piece_starts(film.duration, seconds)
    pieces = [work / f"piece{n}.mkv" for n in range(len(starts))]
    encoded = [work / f"try{n}.mkv" for n in range(len(starts))]
    scores: dict[float, Score] = {}
    try:
        for n, (at, piece) in enumerate(zip(starts, pieces)):
            tell(0.1 * n / len(pieces), tr("Cutting samples ({number} of {total})",
                                           number=n + 1, total=len(pieces)))
            tools.cut(film.path, film.picture.index, at, seconds, piece)
        source_bytes = sum(piece.stat().st_size for piece in pieces)

        def measure(number: float) -> Probe:
            frames: list[float] = []
            size = 0
            for n, (piece, out) in enumerate(zip(pieces, encoded)):
                done = (len(scores) + n / len(pieces)) / max(_EXPECTED_TRIES, len(scores) + 1)
                tell(0.1 + 0.9 * done, tr("Trying {setting} {value:g} (sample {number} of "
                                          "{total})", setting=name, value=number, number=n + 1,
                                          total=len(pieces)))
                tools.encode_piece(piece, out, encoder, number, film.picture)
                size += out.stat().st_size
                frames += tools.score(out, piece)
            scores[number] = quality.pool(frames)
            return Probe(number, target.margin(scores[number]), size / max(1, source_bytes))

        found = search(measure, encoder.lowest, encoder.highest,
                       encoder.usual if start is None else start, worth=worth)
    finally:
        for path in pieces + encoded:
            path.unlink(missing_ok=True)
    best = found.best
    if best is None:
        last = found.tries[-1]
        return Analysis(None, scores.get(last.quality), last.ratio, share * (1 - last.ratio),
                        found.why, found.tries)
    saving = share * (1 - best.ratio)
    return Analysis(best.quality if saving >= min_saving else None, scores[best.quality],
                    best.ratio, saving, "" if saving >= min_saving else "too_big", found.tries)
