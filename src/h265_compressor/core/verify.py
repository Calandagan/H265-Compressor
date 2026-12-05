"""Is the new file the old one with a smaller picture and nothing else changed?

Everything here is checked before the original is touched. Each problem is a
sentence for the person; any problem means the new file is thrown away.
"""
from __future__ import annotations

from h265_compressor.core.media import Media, Stream, _rate

_COLOURS = (("color_range", "rango"), ("color_space", "matriz"),
            ("color_transfer", "transferencia"), ("color_primaries", "primarios"))
_TRACKS = (("audio", "audio"), ("subtitle", "subtítulos"), ("attachment", "adjuntos"))


def compare(before: Media, after: Media) -> list[str]:
    """What the new file lost or changed, from what ffprobe tells of both."""
    old, new = before.picture, after.picture
    if new is None:
        return ["El archivo nuevo no tiene vídeo"]
    problems = []
    if new.codec != "hevc":
        problems.append(f"El vídeo nuevo no es HEVC ({new.codec})")
    if (old.width, old.height) != (new.width, new.height):
        problems.append(f"Cambió el tamaño de la imagen: {old.width}x{old.height} → "
                        f"{new.width}x{new.height}")
    if old.sample_aspect and new.sample_aspect and old.sample_aspect != new.sample_aspect:
        problems.append(f"Cambió la forma del píxel: {old.sample_aspect} → {new.sample_aspect}")
    if new.depth < old.depth:
        problems.append(f"Perdió profundidad de color: {old.depth} → {new.depth} bits")
    if _detail(old.pix_fmt) != _detail(new.pix_fmt):
        problems.append(f"Cambió el detalle de color: {_detail(old.pix_fmt)} → "
                        f"{_detail(new.pix_fmt)}")
    was, now = _rate(old.frame_rate) or old.fps, _rate(new.frame_rate) or new.fps
    if was and abs(now - was) > was * 0.001:
        problems.append(f"Cambió la cadencia: {was:.3f} → {now:.3f} fps".replace(".000", ""))
    for name, word in _COLOURS:
        said = getattr(old, name)
        if said and getattr(new, name) != said:
            problems.append(f"Cambió el color ({word}): {said} → {getattr(new, name) or 'nada'}")
    if old.light != new.light:
        problems.append(f"Cambió el tipo de imagen: {old.light or 'normal'} → "
                        f"{new.light or 'normal'}")
    if old.hdr != new.hdr:
        problems.append("Cambiaron los metadatos HDR (la luz para la que se hizo la película)")
    if abs(after.duration - before.duration) > max(1.0, before.duration * 0.0005):
        problems.append(f"Cambió la duración: {before.duration:.1f} → {after.duration:.1f} s")
    if after.chapters != before.chapters:
        problems.append(f"Cambiaron los capítulos: tenía {before.chapters} y tiene {after.chapters}")
    title = before.tags.get("title")
    if title and after.tags.get("title") != title:
        problems.append(f"Cambió el título: «{title}» → «{after.tags.get('title', '')}»")
    for kind, word in _TRACKS:
        problems += _tracks(_of(before, kind), _of(after, kind), kind, word)
    had, has = _covers(before), _covers(after)
    if len(had) != len(has):
        problems.append(f"Falta la carátula: tenía {len(had)} y tiene {len(has)}")
    elif had != has:
        problems.append("Cambió la carátula: " + ", ".join(
            f"«{was[1] or was[0]}» → «{now[1] or now[0]}»"
            for was, now in zip(had, has) if was != now))
    return problems


def frames(encoded: int, dropped: int, repeated: int, decoded: int) -> list[str]:
    """What the counts of frames tell: `encoded` went into the new file,
    `decoded` could be read back from it."""
    if encoded <= 0:
        return ["La codificación no produjo ningún fotograma"]
    problems = []
    if dropped:
        problems.append(f"ffmpeg descartó {dropped} fotogramas")
    if repeated:
        problems.append(f"ffmpeg repitió {repeated} fotogramas")
    if decoded != encoded:
        problems.append(f"Del archivo nuevo se leen {decoded} fotogramas de {encoded}")
    return problems


def _tracks(old: list[Stream], new: list[Stream], kind: str, word: str) -> list[str]:
    if len(old) != len(new):
        return [f"Faltan pistas de {word}: tenía {len(old)} y tiene {len(new)}"]
    problems = []
    for number, (was, now) in enumerate(zip(old, new), 1):
        which = f"Pista de {word} {number}"
        if kind == "attachment":
            if was.filename != now.filename:
                problems.append(f"{which}: cambió el nombre («{was.filename}» → «{now.filename}»)")
            continue
        if was.codec != now.codec:
            problems.append(f"{which}: cambió el códec ({was.codec} → {now.codec})")
        elif was.channels != now.channels:
            problems.append(f"{which}: cambiaron los canales ({was.channels} → {now.channels})")
        elif _language(was) != _language(now):
            problems.append(f"{which}: cambió el idioma ({was.language} → {now.language})")
        elif was.title != now.title:
            problems.append(f"{which}: cambió su título («{was.title}» → «{now.title}»)")
        elif was.flags != now.flags:
            changed = ", ".join(sorted(was.flags ^ now.flags))
            problems.append(f"{which}: cambió la marca {changed}")
    return problems


def _of(film: Media, kind: str) -> list[Stream]:
    return [stream for stream in film.streams if stream.kind == kind]


def _covers(film: Media) -> list[tuple[str, str]]:
    """The kind and the name of each cover."""
    return [(stream.codec, stream.filename) for stream in film.streams
            if stream.kind == "video" and "attached_pic" in stream.flags]


def _language(stream: Stream) -> str:
    return "" if stream.language == "und" else stream.language


def _detail(pix_fmt: str) -> str:
    return "4:4:4" if "444" in pix_fmt else "4:2:2" if "422" in pix_fmt else "4:2:0"
