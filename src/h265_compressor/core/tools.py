"""ffmpeg and ffprobe at work: the part of the program that touches real video."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from h265_compressor.core import commands, media, plan, process, quality
from h265_compressor.core.commands import Encoder
from h265_compressor.core.media import Media, Picture
from h265_compressor.core.process import Control, Progress

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass(frozen=True)
class Found:
    """Where the tools are and what this ffmpeg can do."""
    ffmpeg: str = ""
    ffprobe: str = ""
    version: str = ""
    x265: bool = False
    nvenc: bool = False
    vmaf: bool = False

    @property
    def usable(self) -> bool:
        return bool(self.ffmpeg and self.ffprobe and self.x265 and self.vmaf)


class Tools:
    def __init__(self, ffmpeg: str, ffprobe: str, work: Path, control: Control | None = None,
                 low_priority: bool = True):
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe
        self.work = Path(work)
        self.control = control
        self.low_priority = low_priority
        self.threads = min(16, os.cpu_count() or 4)

    def probe(self, path: Path) -> Media:
        return media.probe(self.ffprobe, Path(path), Path(path).stat().st_size,
                           ffmpeg=self.ffmpeg)

    def cut(self, source: Path, index: int, start: float, seconds: float, out: Path) -> None:
        self.work.mkdir(parents=True, exist_ok=True)
        self._run(commands.cut(self.ffmpeg, source, index, start, seconds, out))

    def encode_piece(self, piece: Path, out: Path, encoder: Encoder, number: float,
                     picture: Picture) -> None:
        self._run(commands.encode_piece(self.ffmpeg, piece, out, encoder, number, picture))

    def score(self, encoded: Path, reference: Path, every: int = 1,
              on_progress: Callable[[Progress], None] | None = None) -> list[float]:
        """The VMAF score of each frame of `encoded` against `reference`."""
        self.work.mkdir(parents=True, exist_ok=True)
        log = self.work / f"vmaf-{uuid.uuid4().hex}.json"
        try:
            self._run(commands.score(self.ffmpeg, encoded, reference, log.name, self.threads,
                                     every=every, progress=on_progress is not None),
                      cwd=str(self.work), on_progress=on_progress)
            return quality.frames_of(json.loads(log.read_text(encoding="utf-8")))
        finally:
            log.unlink(missing_ok=True)

    def encode(self, film: Media, out: Path, encoder: Encoder, number: float, mark: str,
               on_progress: Callable[[Progress], None] | None = None) -> Progress | None:
        covers = commands.covers(film, Path(out))
        name = f"cover-{uuid.uuid4().hex}"
        files = [self.work / f"{name}-{place}{plan.COVERS[cover.codec][0]}"
                 for place, cover in enumerate(covers)]
        try:
            if covers:
                self.work.mkdir(parents=True, exist_ok=True)
                self._run(commands.take_covers(self.ffmpeg, film.path, covers, files))
            return self._run(commands.encode(self.ffmpeg, film, out, encoder, number, mark, files),
                             on_progress=on_progress)
        finally:
            for file in files:
                file.unlink(missing_ok=True)

    def _run(self, command: list[str], cwd: str | None = None, on_progress=None):
        return process.run(command, cwd=cwd, on_progress=on_progress, control=self.control,
                           low_priority=self.low_priority)


def find(beside: Path | None = None, chosen: str = "") -> Found:
    """Look for ffmpeg and ffprobe: where the person said, beside the program,
    then wherever Windows finds them."""
    for folder in _places(beside, chosen):
        ffmpeg, ffprobe = folder / "ffmpeg.exe", folder / "ffprobe.exe"
        if ffmpeg.is_file() and ffprobe.is_file():
            return look_at(str(ffmpeg), str(ffprobe))
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if ffmpeg and ffprobe:
        return look_at(ffmpeg, ffprobe)
    return Found()


def look_at(ffmpeg: str, ffprobe: str) -> Found:
    """What this ffmpeg can do."""
    version = _ask([ffmpeg, "-hide_banner", "-version"]).splitlines()
    encoders = _ask([ffmpeg, "-hide_banner", "-encoders"])
    filters = _ask([ffmpeg, "-hide_banner", "-filters"])
    words = version[0].split() if version else []
    return Found(ffmpeg, ffprobe, words[2] if len(words) > 2 else "",
                 x265=" libx265 " in encoders, vmaf=" libvmaf " in filters,
                 nvenc=" hevc_nvenc " in encoders and _card_works(ffmpeg))


def _places(beside: Path | None, chosen: str) -> list[Path]:
    places = [Path(chosen)] if chosen else []
    if chosen and Path(chosen).is_file():
        places = [Path(chosen).parent]
    if beside is not None:
        places += [beside / "ffmpeg", beside / "ffmpeg" / "bin", beside]
    return places


def _card_works(ffmpeg: str) -> bool:
    """Whether the graphics card really encodes: the encoder being listed only
    means ffmpeg was built with it."""
    try:
        done = subprocess.run(
            [ffmpeg, "-hide_banner", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
             "color=black:s=256x256:r=24:d=0.25", "-c:v", "hevc_nvenc", "-f", "null", "-"],
            capture_output=True, creationflags=_NO_WINDOW, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def _ask(command: list[str]) -> str:
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", creationflags=_NO_WINDOW, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout


def program_folder() -> Path:
    """The folder of the .exe, or of the source tree when run from it."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]
