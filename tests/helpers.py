"""Builders for what ffprobe prints, so every test says only what matters to it."""
from __future__ import annotations

from pathlib import Path

from h265_compressor.core import media

GB = 1024 ** 3
MB = 1024 ** 2


def video(index: int = 0, **more) -> dict:
    stream = {
        "index": index, "codec_type": "video", "codec_name": "h264", "profile": "High",
        "width": 1920, "height": 1080, "pix_fmt": "yuv420p", "sample_aspect_ratio": "1:1",
        "r_frame_rate": "24000/1001", "avg_frame_rate": "24000/1001",
        "disposition": {"default": 1, "attached_pic": 0}, "tags": {},
    }
    stream.update(more)
    return stream


def cover(index: int, **more) -> dict:
    return video(index, **{"codec_name": "mjpeg", "profile": "Baseline", "pix_fmt": "yuvj420p",
                           "disposition": {"default": 0, "attached_pic": 1}, **more})


def audio(index: int, codec: str = "aac", language: str = "spa", **more) -> dict:
    stream = {"index": index, "codec_type": "audio", "codec_name": codec, "channels": 2,
              "disposition": {"default": 0}, "tags": {"language": language}}
    stream.update(more)
    return stream


def subtitle(index: int, codec: str = "ass", language: str = "spa", **more) -> dict:
    stream = {"index": index, "codec_type": "subtitle", "codec_name": codec,
              "disposition": {"default": 0}, "tags": {"language": language}}
    stream.update(more)
    return stream


def attachment(index: int, name: str = "font.ttf") -> dict:
    return {"index": index, "codec_type": "attachment", "codec_name": "ttf",
            "disposition": {}, "tags": {"filename": name, "mimetype": "font/ttf"}}


def data(index: int) -> dict:
    return {"index": index, "codec_type": "data", "codec_name": "bin_data", "disposition": {},
            "tags": {}}


def told(*streams: dict, duration: float = 1440.0, container: str = "matroska,webm",
         tags: dict | None = None, chapters: int = 0) -> dict:
    """What ffprobe prints for a file with these streams."""
    return {
        "streams": list(streams) or [video(), audio(1)],
        "chapters": [{"id": n} for n in range(chapters)],
        "format": {"format_name": container, "duration": f"{duration:.6f}", "tags": tags or {}},
    }


def a_film(*streams: dict, name: str = "film.mkv", size: int = 2 * GB, **more) -> media.Media:
    """The video ffprobe would describe like this."""
    return media.read(told(*streams, **more), Path("D:/films") / name, size)
