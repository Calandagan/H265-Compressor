"""The ffmpeg commands the program runs, as lists of arguments.

Every option that belongs to the picture carries ":V", ffmpeg's way of saying
"the video tracks that are not covers": the covers travel untouched.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from h265_compressor.core import plan
from h265_compressor.core.media import Media, Picture, Stream

_QUIET = ["-hide_banner", "-v", "error", "-nostdin"]
# Both pictures are scored in this format: the score looks at brightness only,
# and ten bits hold any source without rounding it.
_SCORED_AS = "yuv420p10le"
# Each frame gets the time of its number, the same in both pictures. Paired by
# their own times, a rounding of one millisecond is enough to compare a frame
# with the one before it, and the score of a good encode drops by ten points.
_BY_NUMBER = "setpts=N/(25*TB)"
_NOT_A_COLOUR = ("", "reserved", "unspecified")


@dataclass(frozen=True)
class Encoder:
    """Who makes the new picture: "x265" (the processor) or "nvenc" (the graphics card)."""
    kind: str = "x265"
    preset: str = "slow"

    @property
    def lowest(self) -> int:
        """The quality number under which no film is worth encoding."""
        return 16 if self.kind == "nvenc" else 14

    @property
    def highest(self) -> int:
        return 36 if self.kind == "nvenc" else 32

    @property
    def usual(self) -> int:
        """Where the search starts when nothing is known about the film."""
        return 26 if self.kind == "nvenc" else 22

    def takes(self, picture: Picture) -> bool:
        """Whether this encoder keeps the colour detail and depth of the picture."""
        if self.kind != "nvenc":
            return True
        return _chroma(picture.pix_fmt) == "420" and picture.depth <= 10

    def picture_args(self, quality: float, picture: Picture) -> list[str]:
        """The options that encode the picture with this quality number."""
        if self.kind == "nvenc":
            args = ["-c:V", "hevc_nvenc", "-preset:V", self.preset, "-tune:V", "hq",
                    "-rc:V", "vbr", "-cq:V", f"{quality:g}", "-b:V", "0",
                    "-multipass:V", "fullres", "-spatial-aq:V", "1", "-temporal-aq:V", "1",
                    "-rc-lookahead:V", "32", "-b_ref_mode:V", "middle",
                    "-pix_fmt:V", "p010le", "-profile:V", "main10"]
        else:
            depth = 12 if picture.depth > 10 else 10
            args = ["-c:V", "libx265", "-preset:V", self.preset, "-crf:V", f"{quality:g}",
                    "-pix_fmt:V", f"yuv{_chroma(picture.pix_fmt)}p{depth}le",
                    "-x265-params:V", "log-level=error"]
        for option, value in (("-color_range:V", picture.color_range),
                              ("-colorspace:V", picture.color_space),
                              ("-color_trc:V", picture.color_transfer),
                              ("-color_primaries:V", picture.color_primaries)):
            if value not in _NOT_A_COLOUR:
                args += [option, value]
        # Every frame goes out with exactly the time it came in with.
        return args + ["-fps_mode:V", "passthrough", "-enc_time_base:V", "demux"]


def cut(ffmpeg: str, source: Path, index: int, start: float, seconds: float,
        out: Path) -> list[str]:
    """Copy a piece of the picture, untouched, from the nearest earlier key frame."""
    return [ffmpeg, *_QUIET, "-y", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}",
            "-i", str(source), "-map", f"0:{index}", "-c", "copy", "-an", "-sn", "-dn",
            "-map_chapters", "-1", "-map_metadata", "-1", str(out)]


def encode_piece(ffmpeg: str, piece: Path, out: Path, encoder: Encoder, quality: float,
                 picture: Picture) -> list[str]:
    return [ffmpeg, *_QUIET, "-y", "-i", str(piece), "-map", "0:V:0",
            *encoder.picture_args(quality, picture), "-an", "-sn", str(out)]


def score(ffmpeg: str, encoded: Path, reference: Path, log_name: str, threads: int,
          every: int = 1, start: float | None = None, seconds: float | None = None,
          progress: bool = False) -> list[str]:
    """Score with VMAF how much `encoded` looks like `reference`.

    The score of each frame is written to `log_name` in the folder the command
    runs in. `every` scores one frame of each so many.
    """
    window = [] if start is None else ["-ss", f"{start:.3f}", "-t", f"{seconds:.3f}"]
    told = ["-progress", "pipe:1", "-nostats", "-stats_period", "1"] if progress else []
    sampled = f":n_subsample={every}" if every > 1 else ""
    graph = (f"[0:V:0]{_BY_NUMBER},format={_SCORED_AS}[new];"
             f"[1:V:0]{_BY_NUMBER},format={_SCORED_AS}[old];"
             f"[new][old]libvmaf=n_threads={threads}{sampled}:log_fmt=json:log_path={log_name}")
    return [ffmpeg, *_QUIET, *told, *window, "-i", str(encoded), *window, "-i", str(reference),
            "-lavfi", graph, "-f", "null", "-"]


def covers(film: Media, out: Path) -> list[Stream]:
    """The covers that have to be carried by hand into `out`.

    Matroska keeps a cover as an attached file. ffmpeg reads it as a picture
    track and, left to itself, writes it back as one more video track.
    """
    return [] if plan.container_of(out) in plan.MP4_FAMILY else plan.covers(film)


def take_covers(ffmpeg: str, source: Path, covers: Sequence[Stream],
                files: Sequence[Path]) -> list[str]:
    """Write each cover to its file, byte for byte."""
    command = [ffmpeg, *_QUIET, "-y", "-i", str(source)]
    for cover, file in zip(covers, files):
        command += ["-map", f"0:{cover.index}", "-c", "copy", "-frames:v", "1", "-update", "1",
                    "-f", "image2", str(file)]
    return command


def encode(ffmpeg: str, film: Media, out: Path, encoder: Encoder, quality: float,
           mark: str, cover_files: Sequence[Path] = ()) -> list[str]:
    """Make the new file: the picture encoded, everything else as it is.

    `cover_files` are the covers `take_covers` wrote, in the order of `covers`.
    """
    carried = list(zip(covers(film, out), cover_files))
    command = [ffmpeg, *_QUIET, "-y", "-progress", "pipe:1", "-nostats", "-stats_period", "1",
               "-i", str(film.path), "-map", "0"]
    if film.count("data"):
        command += ["-map", "-0:d"]
    for cover, _file in carried:
        command += ["-map", f"-0:{cover.index}"]
    command += ["-c", "copy", *encoder.picture_args(quality, film.picture),
                "-max_muxing_queue_size", "9999", "-map_metadata", "0", "-map_chapters", "0"]
    for tag in film.picture.stale_tags:
        command += ["-metadata:s:V:0", f"{tag}="]
    # When no mark is given by hand, ffmpeg chooses a default track of each kind
    # that has several and none marked. Saying those of the picture, as they
    # are, is enough for it to leave every other track as it came.
    marks = next((stream.flags for stream in film.streams
                  if stream.index == film.picture.index), frozenset())
    command += ["-disposition:V:0", "+".join(sorted(marks - {"attached_pic"})) or "0"]
    # The name of a file being made does not tell ffmpeg what kind of file it is
    # (and ".m4v" would tell it wrong: an iPod file, which takes no HEVC).
    command += ["-f", plan.format_of(out)]
    if plan.container_of(out) in plan.MP4_FAMILY:
        if not film.tags.get("comment"):
            command += ["-metadata", f"comment={mark}"]
        # The comment may be somebody's: the track of the new picture always says it.
        command += ["-metadata:s:V:0", f"handler_name={mark}", "-movflags", "+faststart",
                    "-tag:V", "hvc1"]
    else:
        # Without this ffmpeg marks the first sound and the first subtitles as
        # the default ones when none was.
        command += ["-metadata", f"{plan.MARK_TAG}={mark}", "-default_mode", "passthrough"]
    for number, (cover, file) in enumerate(carried, film.count("attachment")):
        _suffix, kind = plan.COVERS[cover.codec]
        command += ["-attach", str(file), f"-metadata:s:t:{number}", f"mimetype={kind}",
                    f"-metadata:s:t:{number}", f"filename={cover.filename or file.name}"]
    return command + [str(out)]


def _chroma(pix_fmt: str) -> str:
    return "444" if "444" in pix_fmt else "422" if "422" in pix_fmt else "420"
