"""Stand-ins for ffmpeg: they make files and scores the way a real film would,
without encoding anything."""
from __future__ import annotations

import dataclasses
import threading
from pathlib import Path

from h265_compressor.core.media import Media, Unreadable
from h265_compressor.core.process import Progress, Stopped, ToolFailed

PIECE_BYTES = 10_000


class FakeTools:
    """A film whose loss starts to show at the quality number `crossing`."""

    def __init__(self, work: Path, crossing: float = 24.5, size_at_20: float = 0.5,
                 slope: float = 0.8, asked: float = 95.0):
        self.work = Path(work)
        self.crossing = crossing
        self.size_at_20 = size_at_20
        self.slope = slope
        self.asked = asked
        self.cuts: list[tuple] = []
        self.tried: list[float] = []
        self.scored: list[tuple] = []
        self.encoded: list[tuple] = []
        self.bad_piece: str | None = None  # the name of a piece that always looks bad
        self.fail_cut = False
        self.whole_film_drop = 0.0  # how much lower the whole film scores than its pieces
        self.frames = 1000
        self.dropped = 0
        self.fail_encode: Exception | None = None  # raised after the new file is half written
        self.bloat = False  # the new file comes out as big as the old
        self.lose_sound = False  # the new file comes out without its sound
        self.unreadable_frames = 0  # frames of the new file that cannot be read back
        self.encoders: list = []
        self.films: dict[Path, Media] = {}  # what ffprobe tells of each film of the library
        self.probed: list[Path] = []
        self.gate = None  # a threading.Event the encode waits for, to be caught half way
        self.started = threading.Event()  # set when an encode is waiting at the gate
        self.control = None  # the Control that can stop an encode waiting at the gate
        self._quality_of: dict[Path, float] = {}
        self._source_of: dict[Path, tuple] = {}
        self._made: dict[Path, str] = {}  # the mark of the last film encoded from each source

    def ratio(self, quality: float) -> float:
        return self.size_at_20 * 0.89 ** (quality - 20)

    def cut(self, source, index, start, seconds, out) -> None:
        if self.fail_cut:
            raise ToolFailed(1, "Invalid data found when processing input")
        self.cuts.append((Path(source), index, start, seconds))
        Path(out).write_bytes(b"p" * PIECE_BYTES)

    def encode_piece(self, piece, out, encoder, quality, picture) -> None:
        if quality not in self.tried:
            self.tried.append(quality)
        self._quality_of[Path(out)] = quality
        Path(out).write_bytes(b"e" * int(Path(piece).stat().st_size * self.ratio(quality)))

    def score(self, encoded, reference, every=1, on_progress=None) -> list[float]:
        self.scored.append((Path(encoded), Path(reference), every))
        quality = self._quality_of[Path(encoded)]
        value = self.asked + self.slope * (self.crossing - quality)
        a_piece = Path(reference).name.startswith("piece")
        if not a_piece:
            value -= self.whole_film_drop
        elif self.bad_piece and Path(reference).name == self.bad_piece:
            value -= 30
        if on_progress:
            on_progress(Progress(frame=self.frames - self.unreadable_frames, done=True))
        return [min(100.0, value)] * (100 if a_piece else self.frames // every)

    def encode(self, film, out, encoder, quality, mark, on_progress=None) -> Progress:
        self.encoded.append((film.path, Path(out), quality, mark))
        self.encoders.append(encoder)
        self._quality_of[Path(out)] = quality
        self._source_of[Path(out)] = (film, mark)
        self._made[film.path] = mark
        share = film.video_share
        size = int(film.size * (1 - share) + film.size * share * self.ratio(quality))
        Path(out).write_bytes(b"n" * (film.size if self.bloat else size))
        if self.gate is not None:
            if on_progress:
                on_progress(Progress(frame=self.frames // 2, seconds=film.duration / 2, fps=14.0))
            self.started.set()
            while not self.gate.wait(0.01):
                if self.control is not None and self.control.stopped:
                    raise Stopped()
        if self.fail_encode:
            raise self.fail_encode
        last = Progress(frame=self.frames, seconds=film.duration, drop=self.dropped, done=True)
        if on_progress:
            on_progress(last)
        return last

    def probe(self, path) -> Media:
        """What ffprobe would tell of a film of the library, or of a file this fake encoded."""
        path = Path(path)
        self.probed.append(path)
        if path in self.films and not self._took_its_place(path):
            return self.films[path]
        if path in self.films:
            film, mark = self.films[path], self._made[path]
        elif path in self._source_of:
            film, mark = self._source_of[path]
        else:
            raise Unreadable(str(path))
        picture = dataclasses.replace(film.picture, codec="hevc", pix_fmt="yuv420p10le", depth=10,
                                      stale_tags=())
        streams = tuple(stream for stream in film.streams
                        if not (self.lose_sound and stream.kind == "audio"))
        return dataclasses.replace(film, path=path, size=path.stat().st_size,
                                   pictures=(picture,), streams=streams,
                                   tags={**film.tags, "h265compressor": mark})

    def _took_its_place(self, path: Path) -> bool:
        """Whether a film of the library is now the file this fake encoded from it."""
        if path not in self._made:
            return False
        with open(path, "rb") as file:
            return file.read(1) == b"n"
