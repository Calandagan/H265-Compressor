import errno
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from h265_compressor.core import swap
from h265_compressor.core.swap import SwapError

A_DAY_IN_2020 = 1_590_000_000_000_000_000  # nanoseconds


class Bin:
    """Stands in for the recycle bin: what goes in is no longer on disk."""

    def __init__(self, broken: bool = False):
        self.took: list[Path] = []
        self.broken = broken

    def __call__(self, path: Path) -> None:
        if self.broken:
            raise OSError("the bin is full")
        self.took.append(Path(path))
        os.remove(path)


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.bin = Bin()

    def film(self, name: str = "Film.2000.1080p.mkv", suffix: str = ".mkv"):
        source = self.folder / name
        source.write_bytes(b"the old picture")
        new = swap.temp_for(source, suffix)
        new.write_bytes(b"new")
        return source, new

    def names(self) -> list[str]:
        return sorted(path.name for path in self.folder.iterdir())


class TheNewFileTakesThePlaceOfTheOld(Files):
    def test_under_the_same_name(self):
        source, new = self.film()

        done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)

        self.assertEqual(done.final, source)
        self.assertEqual(source.read_bytes(), b"new")
        self.assertFalse(new.exists())

    def test_the_original_stays_beside_it_when_asked(self):
        source, new = self.film()

        done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)

        self.assertEqual(done.backup, self.folder / "Film.2000.1080p.original.mkv")
        self.assertEqual(done.backup.read_bytes(), b"the old picture")
        self.assertEqual(self.bin.took, [])
        self.assertEqual(done.note, "")

    def test_an_older_original_is_never_overwritten(self):
        source, new = self.film()
        (self.folder / "Film.2000.1080p.original.mkv").write_bytes(b"even older")

        done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)

        self.assertEqual(done.backup.name, "Film.2000.1080p.original.2.mkv")
        self.assertEqual((self.folder / "Film.2000.1080p.original.mkv").read_bytes(), b"even older")

    def test_the_original_goes_to_the_bin_when_asked(self):
        source, new = self.film()

        done = swap.swap(source, new, ".mkv", keep="trash", trash=self.bin)

        self.assertEqual(self.bin.took, [self.folder / "Film.2000.1080p.original.mkv"])
        self.assertIsNone(done.backup)
        self.assertEqual(self.names(), ["Film.2000.1080p.mkv"])

    def test_when_the_bin_does_not_take_it_the_original_stays_and_it_is_told(self):
        source, new = self.film()

        done = swap.swap(source, new, ".mkv", keep="trash", trash=Bin(broken=True))

        self.assertEqual(done.backup.read_bytes(), b"the old picture")
        self.assertIn("papelera", done.note)
        self.assertEqual(source.read_bytes(), b"new")

    def test_the_original_is_deleted_only_when_asked(self):
        source, new = self.film()

        done = swap.swap(source, new, ".mkv", keep="delete", trash=self.bin)

        self.assertIsNone(done.backup)
        self.assertEqual(self.names(), ["Film.2000.1080p.mkv"])
        self.assertEqual(self.bin.took, [])

    def test_the_original_goes_to_a_folder_when_asked(self):
        source, new = self.film()
        vault = self.folder / "vault"

        done = swap.swap(source, new, ".mkv", keep="folder", trash=self.bin, folder=vault)

        self.assertEqual(done.backup, vault / "Film.2000.1080p.mkv")
        self.assertEqual(done.backup.read_bytes(), b"the old picture")
        self.assertEqual(self.names(), ["Film.2000.1080p.mkv", "vault"])

    def test_two_originals_of_the_same_name_fit_in_the_folder(self):
        vault = self.folder / "vault"
        vault.mkdir()
        (vault / "Film.2000.1080p.mkv").write_bytes(b"another film")
        source, new = self.film()

        done = swap.swap(source, new, ".mkv", keep="folder", trash=self.bin, folder=vault)

        self.assertEqual(done.backup, vault / "Film.2000.1080p.2.mkv")
        self.assertEqual((vault / "Film.2000.1080p.mkv").read_bytes(), b"another film")

    def test_an_unknown_way_of_keeping_touches_nothing(self):
        source, new = self.film()

        with self.assertRaises(ValueError):
            swap.swap(source, new, ".mkv", keep="burn", trash=self.bin)

        self.assertEqual(source.read_bytes(), b"the old picture")

    def test_the_dates_of_the_original_pass_to_the_new_file(self):
        source, new = self.film()
        os.utime(source, ns=(A_DAY_IN_2020, A_DAY_IN_2020))
        swap.set_created(source, A_DAY_IN_2020)

        done = swap.swap(source, new, ".mkv", keep="trash", trash=self.bin)

        times = os.stat(done.final)
        self.assertEqual(times.st_mtime_ns, A_DAY_IN_2020)
        self.assertAlmostEqual(times.st_ctime_ns, A_DAY_IN_2020, delta=1000)


class AContainerThatChanges(Files):
    def test_the_new_file_keeps_the_name_and_takes_its_own_extension(self):
        source, new = self.film("clip.avi", ".mkv")

        done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)

        self.assertEqual(done.final, self.folder / "clip.mkv")
        self.assertEqual(done.final.read_bytes(), b"new")
        self.assertEqual(done.backup, self.folder / "clip.original.avi")
        self.assertEqual(self.names(), ["clip.mkv", "clip.original.avi"])

    def test_a_file_that_already_has_that_name_stops_it_before_anything_moves(self):
        source, new = self.film("clip.avi", ".mkv")
        (self.folder / "clip.mkv").write_bytes(b"somebody else")

        with self.assertRaises(SwapError):
            swap.swap(source, new, ".mkv", keep="trash", trash=self.bin)

        self.assertEqual(source.read_bytes(), b"the old picture")
        self.assertEqual((self.folder / "clip.mkv").read_bytes(), b"somebody else")
        self.assertTrue(new.exists())


class WhenSomethingGoesWrong(Files):
    def test_the_original_comes_back_if_the_new_file_cannot_take_its_name(self):
        source, new = self.film()
        new.unlink()  # the new file vanished

        with self.assertRaises(SwapError):
            swap.swap(source, new, ".mkv", keep="trash", trash=self.bin)

        self.assertEqual(source.read_bytes(), b"the old picture")
        self.assertEqual(self.names(), ["Film.2000.1080p.mkv"])
        self.assertEqual(self.bin.took, [])

    def test_an_original_that_is_gone_stops_it(self):
        source, new = self.film()
        source.unlink()

        with self.assertRaises(SwapError):
            swap.swap(source, new, ".mkv", keep="trash", trash=self.bin)

        self.assertTrue(new.exists())

    def test_a_file_another_program_holds_for_a_moment_is_tried_again(self):
        source, new = self.film()
        held = Held(times=2)

        with mock.patch.object(swap.os, "replace", held), mock.patch.object(swap, "_PAUSE", 0):
            done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)

        self.assertEqual(done.final.read_bytes(), b"new")
        self.assertEqual(done.backup.read_bytes(), b"the old picture")

    def test_an_original_that_cannot_even_return_to_its_name_is_said_where_it_is(self):
        source, new = self.film()
        held = Held(times=99, after=1)  # the original is set aside, then nothing moves

        with mock.patch.object(swap.os, "replace", held), mock.patch.object(swap, "_PAUSE", 0):
            with self.assertRaises(swap.Stranded) as caught:
                swap.swap(source, new, ".mkv", keep="trash", trash=self.bin)

        aside = self.folder / "Film.2000.1080p.original.mkv"
        self.assertEqual(caught.exception.backup, aside)
        self.assertIn(aside.name, str(caught.exception))
        self.assertEqual(aside.read_bytes(), b"the old picture")
        self.assertEqual(self.bin.took, [])


class Held:
    """os.replace as it is while another program holds the file: it fails
    `times` times, after letting `after` moves through."""

    def __init__(self, times: int, after: int = 0):
        self.times, self.after = times, after
        self.real = os.replace

    def __call__(self, source, target):
        if self.after > 0:
            self.after -= 1
        elif self.times > 0:
            self.times -= 1
            raise PermissionError(13, "in use by another process")
        self.real(source, target)


class MovingToAnotherDisk(Files):
    """Windows cannot rename across disks: the file is copied, and only a
    whole copy may take the name."""

    def other_disk(self):
        real = os.replace

        def replace(source, target):
            if Path(source).parent != Path(target).parent:
                raise OSError(errno.EXDEV, "not the same disk")
            real(source, target)
        return mock.patch.object(swap.os, "replace", replace)

    def test_the_original_reaches_a_folder_of_another_disk(self):
        source, new = self.film()
        vault = self.folder / "vault"

        with self.other_disk():
            done = swap.swap(source, new, ".mkv", keep="folder", trash=self.bin, folder=vault)

        self.assertEqual(done.backup.read_bytes(), b"the old picture")
        self.assertEqual(self.names(), ["Film.2000.1080p.mkv", "vault"])
        self.assertEqual([path.name for path in vault.iterdir()], ["Film.2000.1080p.mkv"])

    def test_half_a_copy_never_takes_the_name(self):
        source, new = self.film()
        vault = self.folder / "vault"

        def half(source, target):
            Path(target).write_bytes(b"the old")
            raise OSError(errno.ENOSPC, "the disk is full")

        with self.other_disk(), mock.patch.object(swap.shutil, "copy2", half):
            done = swap.swap(source, new, ".mkv", keep="folder", trash=self.bin, folder=vault)

        self.assertEqual(list(vault.iterdir()), [])
        self.assertEqual(done.backup, self.folder / "Film.2000.1080p.original.mkv")
        self.assertEqual(done.backup.read_bytes(), b"the old picture")
        self.assertIn("carpeta de copias", done.note)

    def test_an_original_that_cannot_be_written_leaves_all_the_same(self):
        source, new = self.film()
        os.chmod(source, stat.S_IREAD)
        vault = self.folder / "vault"

        with self.other_disk():
            done = swap.swap(source, new, ".mkv", keep="folder", trash=self.bin, folder=vault)

        self.addCleanup(os.chmod, done.backup, stat.S_IWRITE)
        self.assertEqual(self.names(), ["Film.2000.1080p.mkv", "vault"])
        self.assertEqual(done.backup.read_bytes(), b"the old picture")


class PuttingTheOriginalBack(Files):
    def test_the_original_returns_and_the_compressed_file_goes_to_the_bin(self):
        source, new = self.film()
        done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)

        swap.restore(source, done.final, done.backup, trash=self.bin)

        self.assertEqual(source.read_bytes(), b"the old picture")
        self.assertEqual(self.names(), ["Film.2000.1080p.mkv"])
        self.assertEqual(len(self.bin.took), 1)

    def test_with_the_extension_it_had(self):
        source, new = self.film("clip.avi", ".mkv")
        done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)

        swap.restore(source, done.final, done.backup, trash=self.bin)

        self.assertEqual(self.names(), ["clip.avi"])
        self.assertEqual(source.read_bytes(), b"the old picture")

    def test_from_the_folder_it_was_moved_to(self):
        source, new = self.film()
        done = swap.swap(source, new, ".mkv", keep="folder", trash=self.bin,
                         folder=self.folder / "vault")

        swap.restore(source, done.final, done.backup, trash=self.bin)

        self.assertEqual(source.read_bytes(), b"the old picture")
        self.assertEqual(list((self.folder / "vault").iterdir()), [])

    def test_without_the_original_nothing_is_touched(self):
        source, new = self.film()
        done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)
        done.backup.unlink()

        with self.assertRaises(SwapError):
            swap.restore(source, done.final, done.backup, trash=self.bin)

        self.assertEqual(source.read_bytes(), b"new")
        self.assertEqual(self.bin.took, [])

    def test_the_original_is_back_even_if_the_bin_does_not_take_the_compressed_file(self):
        source, new = self.film()
        done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)

        note = swap.restore(source, done.final, done.backup, trash=Bin(broken=True))

        self.assertEqual(source.read_bytes(), b"the old picture")
        left = [path for path in self.folder.iterdir() if path != source]
        self.assertEqual([path.read_bytes() for path in left], [b"new"])
        self.assertTrue(swap.is_ours(left[0].name))
        self.assertIn(left[0].name, note)

    def test_all_went_well_and_there_is_nothing_to_tell(self):
        source, new = self.film()
        done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)

        self.assertEqual(swap.restore(source, done.final, done.backup, trash=self.bin), "")

    def test_the_compressed_file_is_not_thrown_away_before_the_original_is_back(self):
        source, new = self.film()
        done = swap.swap(source, new, ".mkv", keep="keep", trash=self.bin)

        def stuck(source, target):
            raise PermissionError(13, "in use by another process")

        with mock.patch.object(swap, "_move", stuck):
            with self.assertRaises(SwapError):
                swap.restore(source, done.final, done.backup, trash=self.bin)

        self.assertEqual(source.read_bytes(), b"new")
        self.assertEqual(done.backup.read_bytes(), b"the old picture")
        self.assertEqual(self.bin.took, [])
        self.assertEqual(self.names(), ["Film.2000.1080p.mkv", "Film.2000.1080p.original.mkv"])


class WhatAnInterruptedExchangeLeft(unittest.TestCase):
    """The power went between setting the original aside and naming the new file."""

    def sort(self, *names):
        found = swap.sort_out([Path("D:/x") / name for name in names])
        return ([path.name for path in found.films], [path.name for path in found.scraps],
                [(aside.name, name.name) for aside, name in found.stranded])

    def test_films_and_nothing_else(self):
        self.assertEqual(self.sort("a.mkv", "b.mp4"), (["a.mkv", "b.mp4"], [], []))

    def test_an_original_kept_beside_its_film_is_not_a_film(self):
        self.assertEqual(self.sort("a.mkv", "a.original.mkv", "a.original.2.mkv"),
                         (["a.mkv"], [], []))
        self.assertEqual(self.sort("clip.mkv", "clip.original.avi"), (["clip.mkv"], [], []))
        self.assertEqual(self.sort("a.mkv", "a_original.mkv"), (["a.mkv"], [], []))

    def test_a_file_half_made_is_a_scrap(self):
        self.assertEqual(self.sort("a.mkv", "a.mkv.h265tmp", "b__TEMP_H265.mkv"),
                         (["a.mkv"], ["a.mkv.h265tmp", "b__TEMP_H265.mkv"], []))

    def test_an_original_left_without_its_name_is_found(self):
        self.assertEqual(self.sort("a.original.mkv", "a.mkv.h265tmp"),
                         ([], ["a.mkv.h265tmp"], [("a.original.mkv", "a.mkv")]))
        self.assertEqual(self.sort("clip.original.avi", "clip.mkv.h265tmp"),
                         ([], ["clip.mkv.h265tmp"], [("clip.original.avi", "clip.avi")]))

    def test_only_in_its_own_folder(self):
        found = swap.sort_out([Path("D:/x/a.original.mkv"), Path("D:/y/a.mkv.h265tmp")])

        self.assertEqual(found.stranded, [])
        self.assertEqual(found.films, [Path("D:/x/a.original.mkv")])

    def test_a_film_that_only_looks_like_a_kept_original_is_a_film(self):
        # Nothing says this program set it aside: it is listed and never renamed.
        self.assertEqual(self.sort("Director's cut.original.mkv"),
                         (["Director's cut.original.mkv"], [], []))


class PuttingBackWhatWasLeftWithoutItsName(Files):
    def test_the_original_takes_its_name_again(self):
        aside = self.folder / "a.original.mkv"
        aside.write_bytes(b"the old picture")

        self.assertTrue(swap.recover(aside, self.folder / "a.mkv"))

        self.assertEqual(self.names(), ["a.mkv"])
        self.assertEqual((self.folder / "a.mkv").read_bytes(), b"the old picture")

    def test_never_over_a_file_that_has_the_name(self):
        aside = self.folder / "a.original.mkv"
        aside.write_bytes(b"the old picture")
        (self.folder / "a.mkv").write_bytes(b"somebody else")

        self.assertFalse(swap.recover(aside, self.folder / "a.mkv"))

        self.assertEqual((self.folder / "a.mkv").read_bytes(), b"somebody else")
        self.assertEqual(aside.read_bytes(), b"the old picture")


class TheNamesOfOurOwnFiles(unittest.TestCase):
    def test_the_file_being_made(self):
        self.assertEqual(swap.temp_for(Path("D:/x/Film.2000.mkv"), ".mkv"),
                         Path("D:/x/Film.2000.mkv.h265tmp"))
        self.assertEqual(swap.temp_for(Path("D:/x/clip.avi"), ".mkv"), Path("D:/x/clip.mkv.h265tmp"))

    def test_the_file_being_made_is_not_a_video_to_whoever_watches_the_folder(self):
        # Jellyfin takes into the library every video file it sees appear.
        from h265_compressor.core import media
        self.assertNotIn(swap.temp_for(Path("D:/x/Film.2000.mkv"), ".mkv").suffix, media.SUFFIXES)

    def test_files_a_scan_must_not_take_for_films(self):
        for name in ("Film.2000.mkv.h265tmp", "Film.2000.mp4.2.h265tmp",
                     "Film.2000.h265tmp.mkv", "Film.2000.original.mkv", "Film.2000.original.2.mkv",
                     "Film__TEMP_H265.mkv", "Film_original.mkv", "Film_original_3.mp4"):
            with self.subTest(name):
                self.assertTrue(swap.is_ours(name))

    def test_films_are_films(self):
        for name in ("Film.2000.mkv", "The.Original.2010.mkv", "original.mkv",
                     "My original film.mp4", "tmp.mkv"):
            with self.subTest(name):
                self.assertFalse(swap.is_ours(name))


if __name__ == "__main__":
    unittest.main()
