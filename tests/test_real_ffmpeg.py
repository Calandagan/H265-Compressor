"""The whole road with the real ffmpeg, on a small film made for the test.

These are the only tests that prove the commands mean to ffmpeg what the
program thinks they mean. They take some seconds and need an ffmpeg with
libx265 and libvmaf; without one they are skipped.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from h265_compressor.core import tools as real
from h265_compressor.core.commands import Encoder
from h265_compressor.core.engine import Engine, Options
from h265_compressor.core.store import Store
from tests.test_swap import Bin

FOUND = real.find()
QUICK = Encoder("x265", "ultrafast")

CHAPTERS = """;FFMETADATA1
title=Prueba
[CHAPTER]
TIMEBASE=1/1000
START=0
END=4000
title=Uno
[CHAPTER]
TIMEBASE=1/1000
START=4000
END=8000
title=Dos
"""
SUBTITLES = "1\n00:00:01,000 --> 00:00:03,000\nHola\n\n2\n00:00:05,000 --> 00:00:07,000\nAdiós\n"


def make_film(folder: Path, name: str = "Prueba.2024.mkv") -> Path:
    """Eight seconds of moving picture with two sounds, a subtitle, a font and chapters."""
    (folder / "chapters.txt").write_text(CHAPTERS, encoding="utf-8")
    (folder / "subs.srt").write_text(SUBTITLES, encoding="utf-8")
    (folder / "Fuente.ttf").write_bytes(b"not really a font" * 50)
    film = folder / name
    done = subprocess.run(
        [FOUND.ffmpeg, "-v", "error", "-nostdin", "-y",
         "-f", "lavfi", "-i", "testsrc2=s=640x360:r=24000/1001:d=8",
         "-f", "lavfi", "-i", "sine=frequency=440:d=8", "-f", "lavfi", "-i", "sine=frequency=880:d=8",
         "-i", str(folder / "subs.srt"), "-i", str(folder / "chapters.txt"),
         "-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:s", "-map_metadata", "4",
         "-map_chapters", "4",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv420p",
         "-color_range", "tv", "-colorspace", "bt709", "-color_trc", "bt709",
         "-color_primaries", "bt709",
         "-c:a", "aac", "-b:a", "96k", "-c:s", "srt",
         "-metadata:s:v:0", "BPS=9999999", "-metadata:s:v:0", "NUMBER_OF_FRAMES=1",
         "-metadata:s:a:0", "language=spa", "-metadata:s:a:0", "title=Latino",
         "-metadata:s:a:1", "language=jpn", "-disposition:a:0", "default",
         "-disposition:a:1", "0", "-metadata:s:s:0", "language=spa",
         "-disposition:s:0", "forced",
         "-attach", str(folder / "Fuente.ttf"), "-metadata:s:t:0", "mimetype=font/ttf",
         str(film)], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    for scrap in ("chapters.txt", "subs.srt", "Fuente.ttf"):
        (folder / scrap).unlink()
    return film


@unittest.skipUnless(FOUND.usable, "needs an ffmpeg with libx265 and libvmaf")
class WithTheRealFfmpeg(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._folder.cleanup)
        cls.root = Path(cls._folder.name)
        cls.library = cls.root / "library"
        cls.library.mkdir()
        cls.tools = real.Tools(FOUND.ffmpeg, FOUND.ffprobe, cls.root / "work", low_priority=False)
        cls.path = make_film(cls.library)
        cls.before_bytes = cls.path.read_bytes()
        cls.before = cls.tools.probe(cls.path)
        cls.store = Store(":memory:")
        cls.addClassCleanup(cls.store.close)
        cls.bin = Bin()
        cls.told = []
        engine = Engine(cls.tools, cls.store, cls.bin)
        cls.result = engine.compress(
            cls.before, cls.path.stat().st_mtime_ns,
            Options(encoder=QUICK, keep="keep", check_every=1, min_saving=0.1),
            lambda stage, done, text: cls.told.append((stage, done, text)))
        cls.after = cls.tools.probe(cls.path) if cls.result.state == "done" else None

    def test_the_film_made_for_the_test_is_what_it_should_be(self):
        before = self.before
        self.assertEqual(before.picture.codec, "h264")
        self.assertEqual([stream.kind for stream in before.streams],
                         ["video", "audio", "audio", "subtitle", "attachment"])
        self.assertEqual(before.chapters, 2)
        self.assertIn("BPS", before.picture.stale_tags)

    def test_the_film_is_replaced_by_a_smaller_one(self):
        self.assertEqual(self.result.state, "done", self.result.text)
        self.assertLess(self.result.after, self.result.before * 0.9)
        self.assertEqual(self.path.stat().st_size, self.result.after)
        self.assertEqual(self.result.backup.read_bytes(), self.before_bytes)
        self.assertEqual(sorted(path.name for path in self.library.iterdir()),
                         ["Prueba.2024.mkv", "Prueba.2024.original.mkv"])

    def test_the_new_picture_is_hevc_of_ten_bits_with_the_same_colours(self):
        picture = self.after.picture
        self.assertEqual((picture.codec, picture.depth, picture.pix_fmt), ("hevc", 10, "yuv420p10le"))
        self.assertEqual((picture.width, picture.height), (640, 360))
        self.assertEqual(picture.frame_rate, "24000/1001")
        self.assertEqual((self.before.picture.color_range, self.before.picture.color_space),
                         ("tv", "bt709"))
        self.assertEqual((picture.color_range, picture.color_space), ("tv", "bt709"))

    def test_everything_else_is_as_it_was(self):
        self.assertEqual([(s.kind, s.codec, s.language, s.title, s.flags, s.channels, s.filename)
                          for s in self.after.streams[1:]],
                         [(s.kind, s.codec, s.language, s.title, s.flags, s.channels, s.filename)
                          for s in self.before.streams[1:]])
        self.assertEqual(self.after.chapters, 2)
        self.assertEqual(self.after.tags["title"], "Prueba")

    def test_the_counts_of_the_old_picture_are_gone(self):
        self.assertNotIn("BPS", self.after.picture.stale_tags)
        self.assertNotIn("NUMBER_OF_FRAMES", self.after.picture.stale_tags)
        self.assertNotEqual(self.after.picture.bit_rate, 9999999)

    def test_the_new_file_is_marked_so_it_is_never_compressed_again(self):
        from h265_compressor.core import plan
        self.assertTrue(plan.marked(self.after))
        self.assertEqual(plan.judge(self.after, Options().rules).reason, "ours")

    def test_every_frame_kept_its_time(self):
        def times(path):
            done = subprocess.run(
                [FOUND.ffprobe, "-v", "error", "-select_streams", "V:0", "-show_entries",
                 "packet=pts_time", "-of", "csv=p=0", str(path)],
                capture_output=True, text=True, check=False)
            return sorted(float(line.split(",")[0]) for line in done.stdout.split() if line.strip(","))

        old, new = times(self.result.backup), times(self.path)
        self.assertEqual(len(old), len(new))
        self.assertEqual(old, new)

    def test_the_whole_film_was_scored(self):
        self.assertGreaterEqual(self.result.score.frames, 190)
        self.assertGreater(self.result.score.mean, 90)

    def test_it_told_every_stage(self):
        self.assertEqual({stage for stage, _done, _text in self.told}, {"measure", "encode", "check"})

    def test_nothing_is_left_in_the_work_folder(self):
        self.assertEqual(list((self.root / "work").iterdir()), [])


@unittest.skipUnless(FOUND.usable, "needs an ffmpeg with libx265 and libvmaf")
class FilmsThatNeedCare(unittest.TestCase):
    """Kinds of file ffmpeg changes behind one's back unless told not to."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.tools = real.Tools(FOUND.ffmpeg, FOUND.ffprobe, self.folder / "work",
                                low_priority=False)

    def make(self, name: str, *args: str) -> Path:
        done = subprocess.run(
            [FOUND.ffmpeg, "-v", "error", "-nostdin", "-y",
             "-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=2",
             "-f", "lavfi", "-i", "sine=frequency=440:d=2", *args,
             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p",
             "-c:a", "aac", str(self.folder / name)], capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        return self.folder / name

    def encode(self, path: Path):
        from h265_compressor.core import plan, swap, verify
        before = self.tools.probe(path)
        new = swap.temp_for(path, plan.suffix_for(before))
        self.tools.encode(before, new, QUICK, 24, plan.mark("x265", "ultrafast", 24, 95.0))
        after = self.tools.probe(new)
        return before, after, new, verify.compare(before, after)

    def test_a_film_x265_already_made_is_known_with_or_without_its_tags(self):
        from h265_compressor.core import plan
        made, bare = self.folder / "made.mkv", self.folder / "bare.mkv"
        for command in (
                ["-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=1", "-c:v", "libx265",
                 "-preset", "ultrafast", "-crf", "23", "-x265-params", "log-level=error",
                 "-pix_fmt", "yuv420p10le", str(made)],
                # Another program takes away what ffmpeg wrote about itself.
                ["-i", str(made), "-map", "0", "-c", "copy", "-map_metadata", "-1",
                 "-map_metadata:s", "-1", "-fflags", "+bitexact", str(bare)]):
            done = subprocess.run([FOUND.ffmpeg, "-v", "error", "-nostdin", "-y", *command],
                                  capture_output=True, text=True, check=False)
            self.assertEqual(done.returncode, 0, done.stderr)

        tagged, untagged = self.tools.probe(made), self.tools.probe(bare)

        self.assertEqual(tagged.picture.remade_with, "x265")
        self.assertEqual((untagged.picture.encoder, untagged.picture.x265_crf), ("", 23.0))
        for film in (tagged, untagged):
            self.assertEqual(plan.judge(film, plan.Rules()).reason, "recompressed")

    def test_sounds_and_subtitles_none_of_which_is_the_default_one(self):
        for name in ("a.srt", "b.srt"):
            (self.folder / name).write_text(SUBTITLES, encoding="utf-8")
        path = self.make(
            "Film.mkv", "-i", str(self.folder / "a.srt"), "-i", str(self.folder / "b.srt"),
            "-map", "0:v", "-map", "1:a", "-map", "1:a", "-map", "2:s", "-map", "3:s",
            "-c:s", "srt", "-disposition:v", "0", "-disposition:a", "0", "-disposition:s", "0",
            "-default_mode", "passthrough")

        before, after, _new, problems = self.encode(path)

        self.assertEqual([stream.flags for stream in before.streams], [frozenset()] * 5)
        self.assertEqual(problems, [])
        self.assertEqual([stream.flags for stream in after.streams], [frozenset()] * 5)

    def test_the_covers_of_a_matroska_file_stay_the_attachments_they_were(self):
        for name, colour in (("cover.jpg", "red"), ("small.png", "blue")):
            subprocess.run([FOUND.ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                            f"color={colour}:s=64x64", "-frames:v", "1", "-update", "1",
                            str(self.folder / name)], check=True)
        (self.folder / "Fuente.ttf").write_bytes(b"not really a font" * 50)
        path = self.make(
            "Film.mkv", "-attach", str(self.folder / "cover.jpg"),
            "-attach", str(self.folder / "Fuente.ttf"), "-attach", str(self.folder / "small.png"),
            "-metadata:s:t:0", "mimetype=image/jpeg", "-metadata:s:t:0", "filename=cover.jpg",
            "-metadata:s:t:1", "mimetype=font/ttf", "-metadata:s:t:1", "filename=Fuente.ttf",
            "-metadata:s:t:2", "mimetype=image/png", "-metadata:s:t:2", "filename=small.png")

        before, after, new, problems = self.encode(path)

        self.assertEqual(problems, [])
        covers = [(s.codec, s.filename) for s in after.streams
                  if s.kind == "video" and "attached_pic" in s.flags]
        self.assertEqual(covers, [("mjpeg", "cover.jpg"), ("png", "small.png")])
        self.assertEqual(len(after.pictures), 1)
        back = self.folder / "back.jpg"
        subprocess.run([FOUND.ffmpeg, "-v", "error", "-y", "-i", str(new), "-map", "0:v:1",
                        "-c", "copy", "-frames:v", "1", "-update", "1", str(back)], check=True)
        self.assertEqual(back.read_bytes(), (self.folder / "cover.jpg").read_bytes())
        self.assertEqual(list((self.folder / "work").iterdir()), [])

    def test_an_mp4_file_with_a_comment_is_marked_all_the_same(self):
        from h265_compressor.core import plan
        path = self.make("Film.mp4", "-metadata", "comment=Regalo de la abuela")

        _before, after, _new, problems = self.encode(path)

        self.assertEqual(problems, [])
        self.assertEqual(after.tags["comment"], "Regalo de la abuela")
        self.assertTrue(plan.marked(after))

    def test_an_m4v_file(self):
        path = self.make("Film.m4v", "-f", "mp4")

        _before, after, new, problems = self.encode(path)

        self.assertEqual(problems, [])
        self.assertEqual(new.name, "Film.m4v.h265tmp")
        self.assertEqual(after.picture.codec, "hevc")
        self.assertIn("mp4", after.container)


@unittest.skipUnless(FOUND.usable, "needs an ffmpeg with libx265 and libvmaf")
class WhatThisFfmpegCanDo(unittest.TestCase):
    def test_it_is_found_with_its_version(self):
        self.assertTrue(Path(FOUND.ffmpeg).is_file())
        self.assertTrue(Path(FOUND.ffprobe).is_file())
        self.assertRegex(FOUND.version, r"\d")

    def test_a_folder_without_tools_falls_back_to_what_windows_finds(self):
        with tempfile.TemporaryDirectory() as folder:
            found = real.find(beside=Path(folder))

        self.assertEqual(found.ffmpeg, shutil.which("ffmpeg"))


if __name__ == "__main__":
    unittest.main()
