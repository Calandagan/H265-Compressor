import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from h265_compressor.core import media, swap
from h265_compressor.core.commands import Encoder
from h265_compressor.core.engine import Engine, Options
from h265_compressor.core.process import Stopped, ToolFailed
from h265_compressor.core.store import Store
from tests.fakes import FakeTools
from tests.helpers import audio, told, video
from tests.test_swap import Bin, Held

SIZE = 100_000
MTIME = 1_590_000_000_000_000_000  # the date of every film of these tests, in nanoseconds


class Compressing(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.work = self.folder / "work"
        self.work.mkdir()
        self.library = self.folder / "library"
        self.library.mkdir()
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.bin = Bin()
        self.tools = FakeTools(self.work)
        self.free = 10 ** 12
        self.engine = Engine(self.tools, self.store, self.bin, free=lambda folder: self.free)

    def film(self, name="e01.mkv", share=0.75, **picture):
        """A real file in the library and what ffprobe tells of it."""
        path = self.library / name
        path.write_bytes(b"o" * SIZE)
        os.utime(path, ns=(MTIME, MTIME))
        picture.setdefault("bit_rate", str(int(SIZE * 8 / 1440 * share)))
        return media.read(told(video(**picture), audio(1), duration=1440.0), path, SIZE)

    def compress(self, film, **options):
        return self.engine.compress(film, MTIME, Options(**options),
                                    lambda stage, done, text: self.told.append((stage, done, text)))

    @property
    def told(self):
        return self.__dict__.setdefault("_told", [])

    def names(self):
        return sorted(path.name for path in self.library.iterdir())


class AFilmWorthCompressing(Compressing):
    def test_the_new_file_takes_its_place(self):
        film = self.film()

        result = self.compress(film)

        self.assertEqual(result.state, "done")
        self.assertEqual(film.path.read_bytes()[:1], b"n")
        self.assertEqual(self.names(), ["e01.mkv"])
        self.assertEqual((result.before, result.after), (SIZE, film.path.stat().st_size))
        self.assertLess(result.after, SIZE * 0.6)
        self.assertEqual(result.quality, 24)
        self.assertAlmostEqual(result.score.mean, 95.4)

    def test_the_original_goes_where_asked(self):
        self.compress(self.film())
        self.assertEqual([path.name for path in self.bin.took], ["e01.original.mkv"])

        kept = self.compress(self.film("e02.mkv"), keep="keep")
        self.assertEqual(kept.backup, self.library / "e02.original.mkv")
        self.assertEqual(kept.backup.read_bytes()[:1], b"o")

    def test_what_was_done_is_written_down(self):
        film = self.film()

        result = self.compress(film, keep="keep")

        entry = self.store.entry(result.entry)
        self.assertEqual((entry["source"], entry["final"]), (str(film.path), str(film.path)))
        self.assertEqual(entry["backup"], str(self.library / "e01.original.mkv"))
        self.assertEqual((entry["before"], entry["after"]), (SIZE, result.after))
        self.assertEqual((entry["encoder"], entry["quality"]), ("x265 slow", 24))
        self.assertAlmostEqual(entry["vmaf"], 95.4)
        self.assertFalse(entry["undone"])
        self.assertGreater(entry["time"], 1_700_000_000)

    def test_the_file_says_how_it_was_made(self):
        self.compress(self.film())

        _source, _out, _quality, mark = self.tools.encoded[0]
        self.assertEqual(mark, "H265Compressor 3 x265 slow 24 vmaf 95.0")

    def test_the_new_file_is_written_beside_the_original(self):
        film = self.film()

        self.compress(film)

        self.assertEqual(self.tools.encoded[0][1], self.library / "e01.mkv.h265tmp")

    def test_the_whole_film_is_scored_one_frame_of_each_five(self):
        film = self.film()

        self.compress(film)

        whole = [(new.name, old, every) for new, old, every in self.tools.scored
                 if not old.name.startswith("piece")]
        self.assertEqual(whole, [("e01.mkv.h265tmp", film.path, 5)])

    def test_it_tells_what_it_is_doing(self):
        self.compress(self.film())

        stages = [stage for stage, _done, _text in self.told]
        self.assertEqual(sorted(set(stages)), ["check", "encode", "measure"])
        self.assertEqual(stages, sorted(stages, key=["measure", "encode", "check"].index))
        self.assertTrue(all(0 <= done <= 1 for _stage, done, _text in self.told))

    def test_what_was_measured_is_not_measured_again(self):
        film = self.film()
        found = self.engine.measure(film, MTIME, Options())
        cuts = len(self.tools.cuts)

        result = self.compress(film)

        self.assertEqual(found.quality, 24)
        self.assertEqual(len(self.tools.cuts), cuts)
        self.assertEqual(result.state, "done")

    def test_the_next_episode_starts_from_the_number_of_the_last(self):
        self.compress(self.film("e01.mkv"))
        self.tools.tried.clear()

        self.compress(self.film("e02.mkv"))

        self.assertEqual(self.tools.tried[0], 24)

    def test_a_container_that_cannot_hold_hevc_becomes_matroska(self):
        film = self.film("clip.avi")

        result = self.compress(film)

        self.assertEqual(result.final, self.library / "clip.mkv")
        self.assertEqual(self.names(), ["clip.mkv"])

    def test_the_card_gives_way_to_the_processor_for_pictures_it_cannot_keep(self):
        self.compress(self.film(pix_fmt="yuv444p"), encoder=Encoder("nvenc", "p7"))

        self.assertEqual(self.tools.encoders[0].kind, "x265")


class FilmsLeftAsTheyAre(Compressing):
    def untouched(self, film):
        self.assertEqual(film.path.read_bytes(), b"o" * SIZE)
        self.assertEqual(self.names(), [film.path.name])
        self.assertEqual(self.bin.took, [])
        self.assertEqual(self.store.history(), [])

    def test_one_the_rules_refuse(self):
        film = self.film(codec_name="av1")

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("skipped", "efficient"))
        self.assertIn("AV1", result.text)
        self.assertEqual(self.tools.cuts, [])
        self.untouched(film)

    def test_one_that_would_hardly_shrink(self):
        self.tools.crossing, self.tools.size_at_20 = 20.5, 0.95
        film = self.film(share=0.9)

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("skipped", "too_big"))
        self.assertIn("%", result.text)
        self.assertEqual(self.tools.encoded, [])
        self.untouched(film)

    def test_one_that_cannot_be_made_smaller_without_showing(self):
        self.tools.crossing, self.tools.size_at_20 = 5.0, 0.1
        film = self.film()

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("skipped", "unreachable"))
        self.untouched(film)

    def test_one_whose_picture_is_a_small_part_of_the_file(self):
        film = self.film(share=0.1)

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("skipped", "small_share"))
        self.untouched(film)

    def test_one_that_came_out_no_smaller(self):
        self.tools.bloat = True
        film = self.film()

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("skipped", "no_gain"))
        self.untouched(film)

    def test_one_without_room_on_the_disk_for_the_new_file(self):
        self.free = SIZE - 1
        film = self.film()

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "no_space"))
        self.assertEqual(self.tools.encoded, [])
        self.untouched(film)

    def test_one_whose_new_file_lost_something(self):
        self.tools.lose_sound = True
        film = self.film()

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "changed"))
        self.assertIn("Audio", result.text)
        self.untouched(film)

    def test_one_whose_new_file_dropped_frames(self):
        self.tools.dropped = 3
        film = self.film()

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "changed"))
        self.untouched(film)

    def test_one_whose_new_file_cannot_be_read_to_the_end(self):
        self.tools.unreadable_frames = 40
        film = self.film()

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "changed"))
        self.assertIn("960", result.text)
        self.untouched(film)

    def test_one_ffmpeg_could_not_encode(self):
        self.tools.fail_encode = ToolFailed(1, "line one\nConversion failed!")
        film = self.film()

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "tool"))
        self.assertIn("Conversion failed!", result.text)
        self.untouched(film)

    def test_one_whose_pieces_could_not_be_cut(self):
        self.tools.fail_cut = True
        film = self.film()

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "tool"))
        self.untouched(film)

    def test_one_that_was_stopped_half_way(self):
        self.tools.fail_encode = Stopped()
        film = self.film()

        with self.assertRaises(Stopped):
            self.compress(film)

        self.untouched(film)

    def test_one_whose_new_name_is_taken(self):
        film = self.film("clip.avi")
        (self.library / "clip.mkv").write_bytes(b"somebody else")

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "name_taken"))
        self.assertEqual(self.tools.encoded, [])
        self.assertEqual(self.names(), ["clip.avi", "clip.mkv"])

    def test_one_that_is_no_longer_the_file_that_was_looked_at(self):
        film = self.film()
        film.path.write_bytes(b"x" * (SIZE // 2))  # replaced after the folder was scanned

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "changed_since"))
        self.assertEqual(self.tools.cuts, [])
        self.assertEqual(film.path.read_bytes(), b"x" * (SIZE // 2))
        self.assertEqual(self.names(), ["e01.mkv"])

    def test_one_that_is_gone(self):
        film = self.film()
        film.path.unlink()

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "gone"))
        self.assertEqual(self.names(), [])

    def test_one_that_changed_while_it_was_being_encoded(self):
        film = self.film()
        score = self.tools.score

        def and_somebody_edits_it(encoded, reference, every=1, on_progress=None):
            frames = score(encoded, reference, every, on_progress)
            if not Path(reference).name.startswith("piece"):
                os.utime(film.path, ns=(MTIME + 10 ** 9, MTIME + 10 ** 9))
            return frames

        self.tools.score = and_somebody_edits_it

        result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "changed_since"))
        self.untouched(film)


class WhenTheLastStepsGoWrong(Compressing):
    def test_a_half_made_file_that_cannot_be_removed_does_not_hide_the_stop(self):
        self.tools.fail_encode = Stopped()
        film = self.film()
        unlink = Path.unlink

        def held(path, missing_ok=False):
            if ".h265tmp" in path.name:
                raise PermissionError(13, "in use by another process")
            unlink(path, missing_ok=missing_ok)

        with mock.patch.object(Path, "unlink", held), mock.patch.object(swap, "_PAUSE", 0):
            with self.assertRaises(Stopped):
                self.compress(film)

        self.assertEqual(film.path.read_bytes(), b"o" * SIZE)

    def test_a_history_that_cannot_be_written_does_not_make_a_failure_of_what_was_done(self):
        film = self.film()
        broken = sqlite3.OperationalError("disk I/O error")

        with mock.patch.object(self.store, "add", side_effect=broken):
            result = self.compress(film, keep="keep")

        self.assertEqual(result.state, "done")
        self.assertIsNone(result.entry)
        self.assertIn("history", result.text)
        self.assertEqual(film.path.read_bytes()[:1], b"n")
        self.assertEqual(result.backup.read_bytes(), b"o" * SIZE)

    def test_an_original_left_without_its_name_keeps_the_new_file_beside_it(self):
        film = self.film()
        held = Held(times=99, after=1)  # the original is set aside, then nothing moves

        with mock.patch.object(swap.os, "replace", held), mock.patch.object(swap, "_PAUSE", 0):
            result = self.compress(film)

        self.assertEqual((result.state, result.reason), ("failed", "stranded"))
        self.assertIn("e01.original.mkv", result.text)
        self.assertEqual(self.names(), ["e01.mkv.h265tmp", "e01.original.mkv"])
        self.assertEqual((self.library / "e01.original.mkv").read_bytes(), b"o" * SIZE)
        # That pair is what tells the next scan to give the original its name back.
        self.assertEqual(swap.sort_out(self.library.iterdir()).stranded,
                         [(self.library / "e01.original.mkv", film.path)])


class WhenTheWholeFilmScoresLessThanItsPieces(Compressing):
    def test_it_is_encoded_once_more_with_a_lower_number(self):
        self.tools.whole_film_drop = 3.0
        film = self.film()

        result = self.compress(film)

        self.assertEqual([quality for _s, _o, quality, _m in self.tools.encoded], [24, 18])
        self.assertEqual((result.state, result.quality), ("done", 18))
        self.assertEqual(film.path.read_bytes()[:1], b"n")

    def test_the_next_episode_starts_from_the_number_that_worked(self):
        self.tools.whole_film_drop = 3.0
        self.compress(self.film("e01.mkv"))

        self.assertEqual(self.store.hint(self.library / "e02.mkv",
                                         "x265/slow/transparent/0.20"), 18)

    def test_twice_is_enough(self):
        self.tools.whole_film_drop = 30.0
        film = self.film()

        result = self.compress(film)

        self.assertEqual(len(self.tools.encoded), 2)
        self.assertEqual((result.state, result.reason), ("failed", "quality"))
        self.assertEqual(film.path.read_bytes(), b"o" * SIZE)
        self.assertEqual(self.names(), ["e01.mkv"])

    def test_not_under_the_lowest_number_of_the_encoder(self):
        self.tools.crossing = 14.5
        self.tools.size_at_20 = 0.2
        self.tools.whole_film_drop = 3.0
        film = self.film()

        result = self.compress(film)

        self.assertEqual([quality for _s, _o, quality, _m in self.tools.encoded], [14])
        self.assertEqual((result.state, result.reason), ("failed", "quality"))


class PuttingAnOriginalBack(Compressing):
    def test_the_original_returns(self):
        film = self.film()
        result = self.compress(film, keep="keep")

        self.engine.undo(result.entry)

        self.assertEqual(film.path.read_bytes(), b"o" * SIZE)
        self.assertEqual(self.names(), ["e01.mkv"])
        self.assertTrue(self.store.entry(result.entry)["undone"])

    def test_what_could_not_be_tidied_is_told(self):
        result = self.compress(self.film(), keep="keep")
        self.assertEqual(self.engine.undo(result.entry), "")

        again = self.compress(self.film("e02.mkv"), keep="keep")
        self.bin.broken = True

        self.assertIn("Recycle Bin", self.engine.undo(again.entry))

    def test_not_without_an_original_to_return(self):
        result = self.compress(self.film())  # the original went to the bin

        with self.assertRaises(ValueError):
            self.engine.undo(result.entry)

    def test_not_twice(self):
        result = self.compress(self.film(), keep="keep")
        self.engine.undo(result.entry)

        with self.assertRaises(ValueError):
            self.engine.undo(result.entry)

    def test_not_over_a_file_that_is_no_longer_the_one_it_made(self):
        film = self.film()
        result = self.compress(film, keep="keep")
        film.path.write_bytes(b"another film, put there by the person")

        with self.assertRaises(ValueError) as refused:
            self.engine.undo(result.entry)

        self.assertIn("no longer", str(refused.exception))
        self.assertEqual(film.path.read_bytes(), b"another film, put there by the person")
        self.assertEqual(self.bin.took, [])
        self.assertFalse(self.store.entry(result.entry)["undone"])


class WhatIsRememberedOfAMeasure(Compressing):
    def test_each_way_of_asking_is_measured_on_its_own(self):
        film = self.film()
        self.engine.measure(film, MTIME, Options())
        cuts = len(self.tools.cuts)

        self.engine.measure(film, MTIME, Options(level="max"))
        self.engine.measure(film, MTIME, Options(min_saving=0.1))
        self.engine.measure(film, MTIME, Options(encoder=Encoder("nvenc", "p7")))

        self.assertEqual(len(self.tools.cuts), cuts * 4)

    def test_a_file_that_changed_is_measured_again(self):
        film = self.film()
        self.engine.measure(film, MTIME, Options())
        cuts = len(self.tools.cuts)

        self.engine.measure(film, MTIME + 1, Options())

        self.assertEqual(len(self.tools.cuts), cuts * 2)

    def test_a_film_the_rules_refuse_is_not_measured(self):
        self.assertIsNone(self.engine.measure(self.film(codec_name="av1"), MTIME, Options()))
        self.assertEqual(self.tools.cuts, [])


if __name__ == "__main__":
    unittest.main()
