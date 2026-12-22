"""Bring ffmpeg when this computer has none: one official build, always the same.

The build is fixed, with its fingerprint, so what arrives is the build this
program was tested with and nothing else. Only ffmpeg.exe, ffprobe.exe and the
build's licence and readme (which say where its source is) are taken out of it.
"""
from __future__ import annotations

import hashlib
import os
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from h265_compressor.i18n import tr

CHUNK = 1 << 20
TIMEOUT = 30  # seconds without a byte before giving up on a place


@dataclass(frozen=True)
class Build:
    version: str
    urls: tuple[str, ...]  # the same file in each place, tried in order
    sha256: str
    size: int


# The "essentials" build of gyan.dev, the one ffmpeg.org points to for Windows:
# it has libx265, libvmaf and hevc_nvenc. Its .7z is smaller, but Python cannot open it.
BUILD = Build(
    "9.1",
    ("https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip",
     "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip"),
    "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
    119_467_219,
)

_TAKEN = {"bin/ffmpeg.exe": "ffmpeg.exe", "bin/ffprobe.exe": "ffprobe.exe",
          "LICENSE": "LICENSE", "README.txt": "README.txt"}
_NEEDED = ("ffmpeg.exe", "ffprobe.exe")


class FetchFailed(Exception):
    """ffmpeg could not be brought; the message says why, for the person."""


def fetch(folder: Path, build: Build = BUILD, told: Callable[[int, int], None] = lambda done, total: None,
          opener=urllib.request.urlopen) -> Path:
    """Download the build, check it is that one, and leave ffmpeg.exe and
    ffprobe.exe in `folder`. What was there stays if anything goes wrong."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / "download.part"
    try:
        why = ""
        for url in build.urls:
            try:
                _download(url, archive, build, told, opener)
                break
            except (OSError, FetchFailed) as error:
                why = _why(error)
        else:
            raise FetchFailed(why)
        _unpack(archive, folder)
    finally:
        archive.unlink(missing_ok=True)
    return folder


def _why(error: Exception) -> str:
    """What went wrong, without the wrapping urllib puts around it."""
    if isinstance(error, urllib.error.HTTPError):
        return f"HTTP {error.code}"
    reason = getattr(error, "reason", error)  # URLError keeps the real cause in .reason
    if isinstance(reason, OSError) and reason.strerror:
        return reason.strerror
    return str(reason) or type(error).__name__


def _download(url: str, archive: Path, build: Build, told, opener) -> None:
    fingerprint, done = hashlib.sha256(), 0
    told(0, build.size)
    with opener(url, timeout=TIMEOUT) as answer, open(archive, "wb") as out:
        while True:
            chunk = answer.read(CHUNK)
            if not chunk:
                break
            done += len(chunk)
            if done > build.size:
                break
            fingerprint.update(chunk)
            out.write(chunk)
            told(done, build.size)
    if done != build.size or fingerprint.hexdigest() != build.sha256:
        raise FetchFailed(tr("what arrived is not the expected file"))


def _unpack(archive: Path, folder: Path) -> None:
    """Take out the files wanted, each under a name of our own: whatever the
    names inside the archive say, nothing is written anywhere else."""
    try:
        with zipfile.ZipFile(archive) as opened:
            found = {}
            for info in opened.infolist():
                parts = info.filename.split("/")
                inside = "/".join(parts[1:]) if len(parts) > 1 else ""
                if inside in _TAKEN and ".." not in parts:
                    found[_TAKEN[inside]] = info
            if not all(name in found for name in _NEEDED):
                raise FetchFailed(tr("ffmpeg.exe and ffprobe.exe are not in what arrived"))
            for name, info in found.items():
                part = folder / (name + ".part")
                with opened.open(info) as source, open(part, "wb") as out:
                    while chunk := source.read(CHUNK):
                        out.write(chunk)
            for name in found:
                os.replace(folder / (name + ".part"), folder / name)
    except zipfile.BadZipFile as error:
        raise FetchFailed(tr("what arrived is not the expected file")) from error
    finally:
        for name in _TAKEN.values():
            (folder / (name + ".part")).unlink(missing_ok=True)
