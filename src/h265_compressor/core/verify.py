"""Is the new file the old one with a smaller picture and nothing else changed?

Everything here is checked before the original is touched. Each problem is a
sentence for the person; any problem means the new file is thrown away.
"""
from __future__ import annotations

from h265_compressor.core.media import Media, Stream, _rate
from h265_compressor.i18n import plural, tr

_COLOURS = ("color_range", "color_space", "color_transfer", "color_primaries")
_TRACKS = ("audio", "subtitle", "attachment")


def compare(before: Media, after: Media) -> list[str]:
    """What the new file lost or changed, from what ffprobe tells of both."""
    old, new = before.picture, after.picture
    if new is None:
        return [tr("The new file has no video")]
    problems = []
    if new.codec != "hevc":
        problems.append(tr("The new video is not HEVC ({codec})", codec=new.codec))
    if (old.width, old.height) != (new.width, new.height):
        problems.append(tr("The picture size changed: {before} → {after}",
                           before=f"{old.width}x{old.height}", after=f"{new.width}x{new.height}"))
    if old.sample_aspect and new.sample_aspect and old.sample_aspect != new.sample_aspect:
        problems.append(tr("The pixel shape changed: {before} → {after}",
                           before=old.sample_aspect, after=new.sample_aspect))
    if new.depth < old.depth:
        problems.append(tr("It lost color depth: {before} → {after} bits",
                           before=old.depth, after=new.depth))
    if _detail(old.pix_fmt) != _detail(new.pix_fmt):
        problems.append(tr("The color detail changed: {before} → {after}",
                           before=_detail(old.pix_fmt), after=_detail(new.pix_fmt)))
    was, now = _rate(old.frame_rate) or old.fps, _rate(new.frame_rate) or new.fps
    if was and abs(now - was) > was * 0.001:
        problems.append(tr("The frame rate changed: {before} → {after} fps",
                           before=_fps(was), after=_fps(now)))
    for name in _COLOURS:
        said = getattr(old, name)
        if said and getattr(new, name) != said:
            problems.append(tr("The color {word} changed: {before} → {after}",
                               word=_colour_word(name), before=said,
                               after=getattr(new, name) or tr("none")))
    if old.light != new.light:
        problems.append(tr("The kind of picture changed: {before} → {after}",
                           before=old.light or tr("normal"), after=new.light or tr("normal")))
    if old.hdr != new.hdr:
        problems.append(tr("The HDR metadata changed (the light the film was made for)"))
    if abs(after.duration - before.duration) > max(1.0, before.duration * 0.0005):
        problems.append(tr("The length changed: {before:.1f} → {after:.1f} s",
                           before=before.duration, after=after.duration))
    if after.chapters != before.chapters:
        problems.append(tr("The chapters changed: it had {before} and has {after}",
                           before=before.chapters, after=after.chapters))
    title = before.tags.get("title")
    if title and after.tags.get("title") != title:
        problems.append(tr("The title changed: {change}",
                           change=_quoted(title, after.tags.get("title", ""))))
    for kind in _TRACKS:
        problems += _tracks(_of(before, kind), _of(after, kind), kind)
    had, has = _covers(before), _covers(after)
    if len(had) != len(has):
        problems.append(tr("A cover is missing: it had {before} and has {after}",
                           before=len(had), after=len(has)))
    elif had != has:
        problems.append(tr("The cover changed: {changes}", changes=", ".join(
            _quoted(was[1] or was[0], now[1] or now[0])
            for was, now in zip(had, has) if was != now)))
    return problems


def frames(encoded: int, dropped: int, repeated: int, decoded: int) -> list[str]:
    """What the counts of frames tell: `encoded` went into the new file,
    `decoded` could be read back from it."""
    if encoded <= 0:
        return [tr("The encode produced no frames")]
    problems = []
    if dropped:
        problems.append(plural(dropped, "ffmpeg dropped {count} frame",
                               "ffmpeg dropped {count} frames"))
    if repeated:
        problems.append(plural(repeated, "ffmpeg repeated {count} frame",
                               "ffmpeg repeated {count} frames"))
    if decoded != encoded:
        problems.append(tr("Only {decoded} of {encoded} frames can be read from the new file",
                           decoded=decoded, encoded=encoded))
    return problems


def _tracks(old: list[Stream], new: list[Stream], kind: str) -> list[str]:
    if len(old) != len(new):
        return [_missing(kind, len(old), len(new))]
    problems = []
    for number, (was, now) in enumerate(zip(old, new), 1):
        which = _track(kind, number)
        if kind == "attachment":
            if was.filename != now.filename:
                problems.append(tr("{track}: the name changed ({change})", track=which,
                                   change=_quoted(was.filename, now.filename)))
            continue
        if was.codec != now.codec:
            problems.append(tr("{track}: the codec changed ({before} → {after})", track=which,
                               before=was.codec, after=now.codec))
        elif was.channels != now.channels:
            problems.append(tr("{track}: the channels changed ({before} → {after})",
                               track=which, before=was.channels, after=now.channels))
        elif _language(was) != _language(now):
            problems.append(tr("{track}: the language changed ({before} → {after})",
                               track=which, before=was.language, after=now.language))
        elif was.title != now.title:
            problems.append(tr("{track}: its title changed ({change})", track=which,
                               change=_quoted(was.title, now.title)))
        elif was.flags != now.flags:
            changed = ", ".join(sorted(was.flags ^ now.flags))
            problems.append(tr("{track}: the {flags} flag changed", track=which, flags=changed))
    return problems


def _missing(kind: str, had: int, has: int) -> str:
    if kind == "audio":
        return tr("Audio tracks are missing: it had {before} and has {after}",
                  before=had, after=has)
    if kind == "subtitle":
        return tr("Subtitle tracks are missing: it had {before} and has {after}",
                  before=had, after=has)
    return tr("Attachments are missing: it had {before} and has {after}", before=had, after=has)


def _track(kind: str, number: int) -> str:
    if kind == "audio":
        return tr("Audio track {number}", number=number)
    if kind == "subtitle":
        return tr("Subtitle track {number}", number=number)
    return tr("Attachment {number}", number=number)


def _colour_word(name: str) -> str:
    return {"color_range": tr("range"), "color_space": tr("matrix"),
            "color_transfer": tr("transfer"), "color_primaries": tr("primaries")}[name]


def _quoted(before: str, after: str) -> str:
    """Two names, the old and the new, each between the quotes of the language."""
    return tr("“{before}” → “{after}”", before=before, after=after)


def _fps(rate: float) -> str:
    return f"{rate:.3f}".replace(".000", "")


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
