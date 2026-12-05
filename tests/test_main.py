import tempfile
import unittest
from pathlib import Path

from h265_compressor import main

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PLACES = {"ProgramFiles(x86)": r"C:\Program Files (x86)", "ProgramFiles": r"C:\Program Files",
          "LOCALAPPDATA": r"C:\Users\ana\AppData\Local"}


class TheWindow(unittest.TestCase):
    def test_edge_shows_the_page_as_a_window_of_its_own(self):
        browser = main.browser(PLACES, lambda path: path == EDGE)

        self.assertEqual(browser, EDGE)
        self.assertEqual(main.window_command(browser, "http://127.0.0.1:47265/"),
                         [EDGE, "--app=http://127.0.0.1:47265/", "--window-size=1320,880"])

    def test_chrome_when_there_is_no_edge(self):
        self.assertEqual(main.browser(PLACES, lambda path: path == CHROME), CHROME)

    def test_neither_of_them(self):
        self.assertIsNone(main.browser(PLACES, lambda path: False))
        self.assertIsNone(main.browser({}, lambda path: True))


class Leaving(unittest.TestCase):
    def test_it_stays_while_someone_is_looking(self):
        self.assertFalse(main.time_to_leave(quiet=0.0, seen=True, busy=False))
        self.assertFalse(main.time_to_leave(quiet=5.0, seen=True, busy=False))

    def test_it_leaves_when_the_window_was_closed_and_nothing_is_going_on(self):
        self.assertTrue(main.time_to_leave(quiet=main.GRACE + 1, seen=True, busy=False))

    def test_it_never_leaves_work_half_done(self):
        self.assertFalse(main.time_to_leave(quiet=10_000.0, seen=True, busy=True))

    def test_it_waits_longer_for_the_window_to_open_the_first_time(self):
        self.assertFalse(main.time_to_leave(quiet=main.GRACE + 1, seen=False, busy=False))
        self.assertTrue(main.time_to_leave(quiet=main.GRACE_TO_OPEN + 1, seen=False, busy=False))


class WhatACrashLeft(unittest.TestCase):
    def test_only_its_own_scraps_leave_the_work_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            for name in ("piece0.mkv", "try3.mkv", "vmaf-0123abcd.json", "cover-0123abcd-0.jpg",
                         "notes.txt", "film.mkv"):
                (work / name).write_bytes(b"x")
            (work / "piece9.mkv.d").mkdir()

            main.clear_work(work)

            self.assertEqual(sorted(path.name for path in work.iterdir()),
                             ["film.mkv", "notes.txt", "piece9.mkv.d"])

    def test_a_work_folder_that_is_not_there_yet(self):
        with tempfile.TemporaryDirectory() as folder:
            main.clear_work(Path(folder) / "work")


class HowItIsStarted(unittest.TestCase):
    def test_as_usual(self):
        asked = main.arguments([])

        self.assertEqual((asked.window, asked.port), (True, main.PORT))

    def test_without_a_window_and_on_another_port(self):
        asked = main.arguments(["--no-window", "--port", "5000"])

        self.assertEqual((asked.window, asked.port), (False, 5000))


class WhereThingsAreKept(unittest.TestCase):
    def test_in_the_folder_windows_gives_each_person_for_programs(self):
        self.assertEqual(main.data_folder({"LOCALAPPDATA": r"C:\Users\ana\AppData\Local"}),
                         Path(r"C:\Users\ana\AppData\Local\H265Compressor"))


if __name__ == "__main__":
    unittest.main()
