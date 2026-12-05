"""Is this video worth a try, and where does the new picture go?"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from h265_compressor.core.media import Media

# Written in the files this program makes, so it never compresses them again:
# every new pass would lose a little quality for almost no space.
MARK = "H265Compressor"
MARK_TAG = "H265COMPRESSOR"  # the Matroska tag that carries it

# Codecs that already do better than HEVC: turning them into HEVC is a step back.
_EFFICIENT = ("av1", "vvc")
# Containers that take HEVC as they are. Any other becomes Matroska.
_KEPT = (".mkv", ".mp4", ".m4v", ".mov")
# These carry their covers by themselves. Matroska keeps a cover as an attached
# file, which has to be taken out and attached again: its extension and its
# kind, by the codec ffprobe gives it.
MP4_FAMILY = (".mp4", ".m4v", ".mov")
COVERS = {"mjpeg": (".jpg", "image/jpeg"), "png": (".png", "image/png"),
          "gif": (".gif", "image/gif"), "bmp": (".bmp", "image/bmp"),
          "tiff": (".tif", "image/tiff"), "webp": (".webp", "image/webp")}
# x265 at this CRF or above has already taken what there was to take: another
# pass would save little and lose quality twice.
_SQUEEZED = 20
# Pictures whose colours a 4:2:0, 4:2:2 or 4:4:4 picture cannot hold: red,
# green and blue kept apart, a palette, or a transparency.
_NOT_YUV = ("gbr", "rgb", "bgr", "argb", "abgr", "0rgb", "0bgr", "x2rgb", "x2bgr", "pal8",
            "yuva", "ya")


@dataclass(frozen=True)
class Rules:
    skip_hevc: bool = False
    skip_hdr: bool = True


@dataclass(frozen=True)
class Verdict:
    go: bool
    reason: str = ""  # a word for the program
    text: str = ""  # a sentence for the person
    notes: tuple = ()  # what the new file will not carry


def judge(film: Media, rules: Rules) -> Verdict:
    """Whether the film is worth measuring, from what its headers say."""
    picture = film.picture
    if picture is None or not picture.width or not picture.height:
        return _no("no_video", "No tiene vídeo")
    if film.duration <= 0:
        return _no("no_length", "No se pudo leer su duración")
    if len(film.pictures) > 1:
        return _no("several_videos", "Tiene más de una pista de vídeo")
    if marked(film):
        return _no("ours", "Ya lo comprimió esta herramienta")
    if picture.remade_with:
        return _no("recompressed", f"Ya recomprimido con {picture.remade_with}: "
                                   "no se le da otra pasada")
    if picture.codec == "hevc" and picture.x265_crf >= _SQUEEZED:
        return _no("recompressed", f"x265 ya lo comprimió a CRF {picture.x265_crf:g}: "
                                   "no se le da otra pasada")
    if picture.codec in _EFFICIENT:
        return _no("efficient", f"Ya usa un códec más eficiente ({picture.codec.upper()})")
    if picture.dolby_vision:
        return _no("dolby_vision", "Dolby Vision: recodificarlo lo estropearía")
    if picture.dynamic:
        return _no("hdr10_plus", "HDR dinámico (HDR10+): recodificarlo perdería esos metadatos")
    if picture.light and rules.skip_hdr:
        return _no("hdr", f"{picture.light}: se deja como está")
    if picture.interlaced:
        return _no("interlaced", "Vídeo entrelazado: se deja como está")
    if picture.rotation % 360:
        return _no("rotated", "Vídeo girado con una marca de rotación: se deja como está")
    if picture.pix_fmt.startswith(_NOT_YUV):
        return _no("colours", "Imagen RGB o con transparencia: se deja como está")
    if suffix_for(film).lower() not in MP4_FAMILY and any(
            cover.codec not in COVERS for cover in covers(film)):
        return _no("cover", "Tiene una carátula de un tipo que no se podría conservar")
    if picture.codec == "hevc" and rules.skip_hevc:
        return _no("hevc", "Ya es HEVC")
    lost = film.count("data")
    notes = (f"No se conservan {lost} pistas de datos" if lost > 1
             else "No se conserva 1 pista de datos",) if lost else ()
    return Verdict(True, notes=notes)


def marked(film: Media) -> bool:
    """Whether this program made the file."""
    return (MARK_TAG.lower() in film.tags or film.tags.get("comment", "").startswith(MARK + " ")
            or (film.picture is not None and film.picture.handler.startswith(MARK + " ")))


def covers(film: Media) -> list:
    """The tracks that are a cover picture, not the film."""
    return [stream for stream in film.streams
            if stream.kind == "video" and "attached_pic" in stream.flags]


def mark(kind: str, preset: str, quality: float, score: float) -> str:
    """What is written in a file this program makes: how it was made."""
    return f"{MARK} 3 {kind} {preset} {quality:g} vmaf {score:.1f}"


def suffix_for(film: Media) -> str:
    """The extension of the new file: its own when the container takes HEVC."""
    suffix = film.path.suffix
    return suffix if suffix.lower() in _KEPT else ".mkv"


def container_of(out: Path) -> str:
    """The extension that says what kind of file `out` is: its own, or the one
    before it when it carries the ending of a file being made."""
    suffix = out.suffix.lower()
    return suffix if suffix in _KEPT else Path(out.stem).suffix.lower()


def format_of(out: Path) -> str:
    """The name ffmpeg gives to the kind of file `out` is."""
    return {".mp4": "mp4", ".m4v": "mp4", ".mov": "mov"}.get(container_of(out), "matroska")


def _no(reason: str, text: str) -> Verdict:
    return Verdict(False, reason, text)
