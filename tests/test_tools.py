import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from h265_compressor.core import tools
from h265_compressor.core.tools import Found

WORKS = dict(version="9.1", x265=True, vmaf=True)


def a_build(folder: Path) -> Path:
    """An ffmpeg as it comes out of its archive: ffmpeg.exe and ffprobe.exe in bin."""
    folder.mkdir(parents=True)
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        (folder / name).write_bytes(b"")
    return folder


class WhereItLooks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.beside = Path(folder.name)

    def test_an_archive_unpacked_next_to_the_program_with_its_own_name(self):
        bin_folder = a_build(self.beside / "ffmpeg-9.1-full_build" / "bin")
        seen = []

        def look_at(ffmpeg, ffprobe):
            seen.append((ffmpeg, ffprobe))
            return Found(ffmpeg, ffprobe, **WORKS)

        with mock.patch.object(tools, "look_at", look_at), \
                mock.patch.object(tools, "_which", lambda name: None):
            found = tools.find(beside=self.beside)

        self.assertEqual(found.ffmpeg, str(bin_folder / "ffmpeg.exe"))
        self.assertEqual(seen, [(str(bin_folder / "ffmpeg.exe"), str(bin_folder / "ffprobe.exe"))])

    def test_the_ffmpeg_folder_comes_before_any_other(self):
        a_build(self.beside / "ffmpeg-9.1-full_build" / "bin")
        chosen = a_build(self.beside / "ffmpeg")

        places = tools._places(self.beside, "")

        self.assertLess(places.index(chosen), places.index(self.beside / "ffmpeg-9.1-full_build" / "bin"))

    def test_the_copy_this_program_downloaded_is_used(self):
        fetched = a_build(self.beside / "data" / "ffmpeg")

        with mock.patch.object(tools, "look_at", lambda ffmpeg, ffprobe: Found(ffmpeg, ffprobe, **WORKS)), \
                mock.patch.object(tools, "_which", lambda name: None):
            found = tools.find(beside=self.beside / "program", fetched=fetched)

        self.assertEqual(found.ffmpeg, str(fetched / "ffmpeg.exe"))

    def test_one_put_next_to_the_program_comes_before_the_downloaded_one(self):
        places = tools._places(self.beside, "", self.beside / "data" / "ffmpeg")

        self.assertLess(places.index(self.beside / "ffmpeg"), places.index(self.beside / "data" / "ffmpeg"))

    def test_a_copy_that_does_not_start_gives_way_to_one_that_does(self):
        broken = a_build(self.beside / "ffmpeg")

        def look_at(ffmpeg, ffprobe):
            if ffmpeg.startswith(str(broken)):
                return Found(ffmpeg, ffprobe)  # no version: it did not answer
            return Found(ffmpeg, ffprobe, **WORKS)

        on_path = {"ffmpeg": r"C:\tools\ffmpeg.exe", "ffprobe": r"C:\tools\ffprobe.exe"}
        with mock.patch.object(tools, "look_at", look_at), \
                mock.patch.object(tools, "_which", on_path.get):
            found = tools.find(beside=self.beside)

        self.assertEqual(found.ffmpeg, r"C:\tools\ffmpeg.exe")
        self.assertTrue(found.usable)

    def test_when_none_works_what_was_found_is_told(self):
        broken = a_build(self.beside / "ffmpeg")

        with mock.patch.object(tools, "look_at", lambda ffmpeg, ffprobe: Found(ffmpeg, ffprobe)), \
                mock.patch.object(tools, "_which", lambda name: None):
            found = tools.find(beside=self.beside)

        self.assertEqual(found.ffmpeg, str(broken / "ffmpeg.exe"))
        self.assertEqual(found.problem, "broken")


class WhereWindowsFindsIt(unittest.TestCase):
    def test_one_installed_after_the_program_started_is_found(self):
        # winget adds its folder to the PATH of the registry; the program
        # still has the PATH it was started with.
        with tempfile.TemporaryDirectory() as folder:
            a_build(Path(folder) / "Links")
            with mock.patch.dict(os.environ, {"PATH": ""}), \
                    mock.patch.object(tools, "_registry_path", lambda: [str(Path(folder) / "Links")]):
                found = tools._which("ffprobe")

            self.assertEqual(Path(found).parent, Path(folder) / "Links")


class WhatIsWrong(unittest.TestCase):
    def test_nothing_found(self):
        self.assertEqual(Found().problem, "missing")
        self.assertFalse(Found().readable)

    def test_found_but_it_does_not_start(self):
        found = Found("ffmpeg.exe", "ffprobe.exe")

        self.assertEqual(found.problem, "broken")
        self.assertFalse(found.readable)

    def test_found_without_what_it_needs(self):
        found = Found("ffmpeg.exe", "ffprobe.exe", "9.1", x265=True, vmaf=False)

        self.assertEqual(found.problem, "lacks")
        self.assertTrue(found.readable)

    def test_nothing_wrong(self):
        self.assertEqual(Found("ffmpeg.exe", "ffprobe.exe", **WORKS).problem, "")

    def test_an_ffprobe_that_does_not_answer_makes_it_broken(self):
        answers = {"-version": "ffmpeg version 9.1 Copyright", "-encoders": " V..... libx265 ",
                   "-filters": " ... libvmaf "}

        def ask(command):
            if "ffprobe" in command[0]:
                return ""
            return answers[command[-1]]

        with mock.patch.object(tools, "_ask", ask), \
                mock.patch.object(tools, "_card_works", lambda ffmpeg: False):
            found = tools.look_at("ffmpeg.exe", "ffprobe.exe")

        self.assertEqual(found.problem, "broken")


if __name__ == "__main__":
    unittest.main()
