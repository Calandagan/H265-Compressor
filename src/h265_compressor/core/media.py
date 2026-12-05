"""What ffprobe tells about a video, as plain data."""
from __future__ import annotations

import dataclasses
import json
import re
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Callable, Mapping

# The extensions the program looks at when it scans a folder.
SUFFIXES = (".mkv", ".mp4", ".m4v", ".mov", ".avi", ".wmv", ".ts", ".m2ts", ".mts", ".flv",
            ".webm", ".mpg", ".mpeg")

# Tags mkvmerge writes on each track with what it counted in it. They can
# carry a language after a dash ("BPS-eng").
_STATISTICS = ("BPS", "DURATION", "NUMBER_OF_FRAMES", "NUMBER_OF_BYTES",
               "_STATISTICS_WRITING_APP", "_STATISTICS_WRITING_DATE_UTC", "_STATISTICS_TAGS")
_INTERLACED = ("tt", "bb", "tb", "bt")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# What a frame says of the light of an HDR10 film, the same for the whole film...
_MASTERED = ("Mastering display metadata", "Content light level metadata")
# ...and the words in the names of what changes scene by scene (HDR10+ and its
# kin), which no encoder here carries into the new picture.
_SCENE_BY_SCENE = ("Dynamic", "Vivid", "Dolby")


# x265 writes its version and every setting it used in the first frame.
_X265_SIGNS = re.compile(r"x265 \(build \d+\)[^\x00]{0,600}?options: ([^\x00]{0,6000})")


class Unreadable(Exception):
    """ffprobe could not make sense of the file."""


@dataclass(frozen=True)
class Stream:
    """One track of the file, with what tells it apart from the others."""
    index: int
    kind: str  # video, audio, subtitle, attachment or data
    codec: str
    language: str = ""
    title: str = ""
    flags: frozenset = frozenset()  # the dispositions that are set: default, forced...
    channels: int = 0
    bit_rate: int = 0  # 0 when nobody counted it
    filename: str = ""  # of an attachment


@dataclass(frozen=True)
class Picture:
    """A video track that holds the film itself (a cover is not one)."""
    index: int
    codec: str
    profile: str = ""
    width: int = 0
    height: int = 0
    pix_fmt: str = ""
    depth: int = 8
    frame_rate: str = ""
    average_rate: str = ""
    sample_aspect: str = ""
    field_order: str = ""
    color_range: str = ""
    color_space: str = ""
    color_transfer: str = ""
    color_primaries: str = ""
    dolby_vision: bool = False
    frames: int = 0  # 0 when nobody counted them
    bit_rate: int = 0  # 0 when nobody counted it
    encoder: str = ""
    stale_tags: tuple = ()  # counts of this picture that a new picture makes false
    rotation: int = 0  # degrees a mark tells players to turn the picture
    handler: str = ""  # the name an MP4 file gives to whoever wrote the track
    hdr: str = ""  # the light an HDR film was made for, as its first frame tells it
    dynamic: bool = False  # that light is also told scene by scene (HDR10+)
    x265_crf: float = 0.0  # the CRF x265 wrote in the picture that it used; 0 if it tells none

    @property
    def remade_with(self) -> str:
        """The encoder ffmpeg says it made this HEVC picture with ("x265", "NVENC"):
        the film is already somebody's re-encode. "" when ffmpeg says no such thing."""
        if self.codec != "hevc":
            return ""
        name = self.encoder.lower()
        return "x265" if "libx265" in name else "NVENC" if "nvenc" in name else ""

    @property
    def light(self) -> str:
        """The kind of high dynamic range of the picture, "" for an ordinary one."""
        if self.dolby_vision:
            return "Dolby Vision"
        if self.dynamic:
            return "HDR10+"
        return {"smpte2084": "HDR10", "arib-std-b67": "HLG"}.get(self.color_transfer, "")

    @property
    def interlaced(self) -> bool:
        return self.field_order in _INTERLACED

    @property
    def fps(self) -> float:
        return _rate(self.average_rate) or _rate(self.frame_rate)


@dataclass(frozen=True)
class Media:
    path: Path
    size: int
    duration: float
    container: str
    streams: tuple
    pictures: tuple
    chapters: int
    tags: Mapping[str, str]

    @property
    def picture(self) -> Picture | None:
        return self.pictures[0] if self.pictures else None

    def count(self, kind: str) -> int:
        return sum(1 for stream in self.streams if stream.kind == kind)

    @property
    def video_bit_rate(self) -> int:
        """Bits per second of the picture: counted, or what the sound leaves."""
        if self.picture and self.picture.bit_rate:
            return self.picture.bit_rate
        if self.duration <= 0:
            return 0
        sound = sum(stream.bit_rate for stream in self.streams if stream.kind == "audio")
        return max(0, int(self.size * 8 / self.duration) - sound)

    @property
    def video_share(self) -> float:
        """How much of the file is picture, from 0 to 1."""
        if self.duration <= 0 or self.size <= 0:
            return 0.0
        return min(1.0, self.video_bit_rate * self.duration / 8 / self.size)


def probe_command(ffprobe: str, path: Path) -> list[str]:
    return [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
            "-show_chapters", str(path)]


def first_frame_command(ffprobe: str, path: Path, index: int) -> list[str]:
    return [ffprobe, "-v", "error", "-select_streams", str(index), "-show_frames",
            "-read_intervals", "%+#1", "-print_format", "json", str(path)]


def signature_command(ffmpeg: str, path: Path, index: int) -> list[str]:
    """The first frames of a picture, as they are: x265 signs inside them."""
    return [ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-map", f"0:{index}",
            "-c:v", "copy", "-frames:v", "2", "-f", "hevc", "pipe:1"]


def probe(ffprobe: str, path: Path, size: int,
          run: Callable[[list[str]], str] | None = None, ffmpeg: str | None = None) -> Media:
    """Ask ffprobe about a file.

    Two kinds of film are asked something more, written in their frames and
    not in their headers: an HDR film, the light it was made for; an HEVC film
    that does not name its encoder, what x265 signed in it (this one needs
    `ffmpeg`, and no remux takes it away).
    """
    run = run or _run
    try:
        told = json.loads(run(probe_command(ffprobe, path)))
    except ValueError:
        raise Unreadable(str(path)) from None
    film = read(told, path, size)
    picture = film.picture
    if picture is None:
        return film
    more = {}
    if picture.light and not picture.dolby_vision:
        more.update(_light(run(first_frame_command(ffprobe, path, picture.index))))
    if ffmpeg and picture.codec == "hevc" and not picture.remade_with:
        more["x265_crf"] = _x265_crf(run(signature_command(ffmpeg, path, picture.index)))
    if not more:
        return film
    return dataclasses.replace(
        film, pictures=(dataclasses.replace(picture, **more), *film.pictures[1:]))


def read(told: dict, path: Path, size: int) -> Media:
    """The video an answer of ffprobe describes."""
    listed = told.get("streams") if isinstance(told, dict) else None
    form = told.get("format") if isinstance(told, dict) else None
    if not listed or not isinstance(form, dict) or not form.get("format_name"):
        raise Unreadable(str(path))
    streams = tuple(_stream(one) for one in listed)
    pictures = tuple(_picture(one) for one in listed
                     if one.get("codec_type") == "video"
                     and not (one.get("disposition") or {}).get("attached_pic"))
    return Media(
        path=path, size=size, duration=_float(form.get("duration")),
        container=form["format_name"], streams=streams, pictures=pictures,
        chapters=len(told.get("chapters") or ()),
        tags={key.lower(): str(value) for key, value in (form.get("tags") or {}).items()})


# What decides whether a film may be touched at all and only its frames tell.
_TOLD_BY_THE_FRAMES = ("hdr", "dynamic", "x265_crf")


def to_dict(film: Media) -> dict:
    """A film as plain values that can be written down."""
    told = dataclasses.asdict(film)
    told["path"] = str(film.path)
    told["tags"] = dict(film.tags)
    for stream in told["streams"]:
        stream["flags"] = sorted(stream["flags"])
    return told


def from_dict(told: dict) -> Media:
    """The film `to_dict` wrote down. Raises if it was written by another version."""
    try:
        for picture in told["pictures"]:
            for name in _TOLD_BY_THE_FRAMES:
                picture[name]  # one written down without it has to be asked again
        return Media(
            path=Path(told["path"]), size=told["size"], duration=told["duration"],
            container=told["container"], chapters=told["chapters"], tags=dict(told["tags"]),
            streams=tuple(Stream(**{**stream, "flags": frozenset(stream["flags"])})
                          for stream in told["streams"]),
            pictures=tuple(Picture(**{**picture, "stale_tags": tuple(picture["stale_tags"])})
                           for picture in told["pictures"]))
    except (KeyError, TypeError) as error:
        raise ValueError("not a film this version wrote") from error


def _run(command: list[str]) -> str:
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", creationflags=_NO_WINDOW, check=False)
    return done.stdout


def _stream(one: dict) -> Stream:
    kind = one.get("codec_type")
    tags = _tags(one)
    return Stream(
        index=_int(one.get("index")),
        kind=kind if kind in ("video", "audio", "subtitle", "attachment") else "data",
        codec=one.get("codec_name") or "",
        language=tags.get("language", ""),
        title=tags.get("title", ""),
        flags=frozenset(name for name, on in (one.get("disposition") or {}).items() if on),
        channels=_int(one.get("channels")),
        bit_rate=_int(one.get("bit_rate")) or _counted(one, "BPS"),
        filename=tags.get("filename", ""))


def _picture(one: dict) -> Picture:
    tags = _tags(one)
    pix_fmt = one.get("pix_fmt") or ""
    side_data = [data for data in one.get("side_data_list") or () if isinstance(data, dict)]
    side = [str(data.get("side_data_type", "")) for data in side_data]
    return Picture(
        rotation=next((_int(data["rotation"]) for data in side_data if "rotation" in data), 0),
        handler=tags.get("handler_name", ""),
        index=_int(one.get("index")), codec=one.get("codec_name") or "",
        profile=_known(one.get("profile")), width=_int(one.get("width")),
        height=_int(one.get("height")), pix_fmt=pix_fmt, depth=_depth(pix_fmt),
        frame_rate=one.get("r_frame_rate") or "", average_rate=one.get("avg_frame_rate") or "",
        sample_aspect=_known(one.get("sample_aspect_ratio")),
        field_order=_known(one.get("field_order")), color_range=_known(one.get("color_range")),
        color_space=_known(one.get("color_space")),
        color_transfer=_known(one.get("color_transfer")),
        color_primaries=_known(one.get("color_primaries")),
        dolby_vision=any("DOVI" in name for name in side),
        frames=_int(one.get("nb_frames")) or _counted(one, "NUMBER_OF_FRAMES"),
        bit_rate=_int(one.get("bit_rate")) or _counted(one, "BPS"),
        encoder=tags.get("encoder", ""),
        stale_tags=tuple(name for name in (one.get("tags") or {})
                         if name.split("-")[0].upper() in _STATISTICS))


def _light(answer: str) -> dict:
    """What the first frame of an HDR picture tells of its light."""
    try:
        side = [data for data in json.loads(answer)["frames"][0].get("side_data_list") or ()
                if isinstance(data, dict)]
    except (ValueError, LookupError, TypeError, AttributeError):
        return {}
    kinds = [str(data.get("side_data_type", "")) for data in side]
    mastered = sorted(
        [kind, sorted((name, _exact(value)) for name, value in data.items()
                      if name != "side_data_type")]
        for kind, data in zip(kinds, side) if kind in _MASTERED)
    return {"hdr": json.dumps(mastered) if mastered else "",
            "dynamic": any(word in kind for kind in kinds for word in _SCENE_BY_SCENE)}


def _x265_crf(answer: str) -> float:
    """The CRF x265 says, in its signature, that it encoded the picture with."""
    found = _X265_SIGNS.search(answer)
    if found is None:
        return 0.0
    options = dict(word.partition("=")[::2] for word in found[1].split())
    return _float(options.get("crf")) if options.get("rc") == "crf" else 0.0


def _exact(value) -> str:
    """A number the same however it was written: "34000/50000" is "17/25"."""
    try:
        return str(Fraction(str(value)))
    except (ValueError, ZeroDivisionError):
        return str(value)


def _tags(one: dict) -> dict[str, str]:
    return {key.lower(): str(value) for key, value in (one.get("tags") or {}).items()}


def _counted(one: dict, name: str) -> int:
    """A count mkvmerge left in the tags of a track, whatever its language."""
    for key, value in (one.get("tags") or {}).items():
        if key.split("-")[0].upper() == name:
            return _int(value)
    return 0


def _depth(pix_fmt: str) -> int:
    found = re.search(r"(\d\d)(?:le|be)$", pix_fmt)
    return int(found.group(1)) if found else 8


def _known(value) -> str:
    return "" if value in (None, "unknown", "N/A") else str(value)


def _int(value) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _rate(text: str) -> float:
    above, _slash, below = text.partition("/")
    top, bottom = _float(above), _float(below or "1")
    return top / bottom if top > 0 and bottom > 0 else 0.0
