import tempfile
import threading
import unittest
from pathlib import Path

from h265_compressor.core.analysis import Analysis
from h265_compressor.core.quality import Score
from h265_compressor.core.search import Probe
from h265_compressor.core.store import Store
from tests.helpers import a_film, attachment, audio, cover, subtitle, video


class Stored(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)


class WhatFfprobeToldIsRemembered(Stored):
    def test_a_film_comes_back_as_it_was(self):
        film = a_film(video(tags={"BPS": "5", "ENCODER": "x"}, side_data_list=[
            {"side_data_type": "DOVI configuration record"}]),
            audio(1, "eac3", "eng", channels=6, disposition={"default": 1, "original": 1}),
            subtitle(2), attachment(3, "Arial.ttf"), cover(4), chapters=3, tags={"Title": "Ronin"})
        self.store.keep_media(film, mtime=111)

        self.assertEqual(self.store.media(film.path, film.size, 111), film)

    def test_a_file_that_changed_is_not_the_same_film(self):
        film = a_film(video())
        self.store.keep_media(film, mtime=111)

        self.assertIsNone(self.store.media(film.path, film.size + 1, 111))
        self.assertIsNone(self.store.media(film.path, film.size, 112))
        self.assertIsNone(self.store.media(Path("D:/other.mkv"), film.size, 111))

    def test_the_newest_answer_replaces_the_old(self):
        self.store.keep_media(a_film(video(codec_name="h264")), mtime=1)
        newer = a_film(video(codec_name="hevc"), size=5)
        self.store.keep_media(newer, mtime=2)

        self.assertEqual(self.store.media(newer.path, 5, 2).picture.codec, "hevc")

    def test_what_an_older_version_stored_is_as_good_as_nothing(self):
        film = a_film(video())
        self.store.keep_media(film, mtime=1)
        self.store._write("UPDATE films SET media = ?", ('{"path": "x", "unknown": 1}',))

        self.assertIsNone(self.store.media(film.path, film.size, 1))


class WhatWasMeasuredIsRemembered(Stored):
    FOUND = Analysis(24.0, Score(95.4, 91.0, 88.5, 400), 0.31, 0.52, "",
                     (Probe(22.0, 1.5, 0.4), Probe(24.0, 0.4, 0.31), Probe(25.0, -0.2, 0.28)))

    def test_an_analysis_comes_back_as_it_was(self):
        path = Path("D:/films/a.mkv")
        self.store.keep_analysis(path, 10, 1, "x265/slow/transparent", self.FOUND)

        self.assertEqual(self.store.analysis(path, 10, 1, "x265/slow/transparent"), self.FOUND)

    def test_one_that_found_nothing_too(self):
        nothing = Analysis(None, None, 0.9, 0.05, "too_big", (Probe(22.0, -1.0, 0.9),))
        path = Path("D:/films/a.mkv")
        self.store.keep_analysis(path, 10, 1, "k", nothing)

        self.assertEqual(self.store.analysis(path, 10, 1, "k"), nothing)

    def test_each_way_of_encoding_has_its_own(self):
        path = Path("D:/films/a.mkv")
        self.store.keep_analysis(path, 10, 1, "x265/slow/transparent", self.FOUND)

        self.assertIsNone(self.store.analysis(path, 10, 1, "nvenc/p7/transparent"))
        self.assertIsNone(self.store.analysis(path, 10, 1, "x265/slow/max"))

    def test_a_file_that_changed_was_never_measured(self):
        path = Path("D:/films/a.mkv")
        self.store.keep_analysis(path, 10, 1, "k", self.FOUND)

        self.assertIsNone(self.store.analysis(path, 11, 1, "k"))
        self.assertIsNone(self.store.analysis(path, 10, 2, "k"))

    def test_the_last_number_used_in_a_folder_is_a_good_first_guess(self):
        self.store.keep_analysis(Path("D:/show/s1/e01.mkv"), 10, 1, "k", self.FOUND)
        self.store.keep_analysis(Path("D:/show/s2/e01.mkv"), 10, 1, "k",
                                 Analysis(19.0, Score(95, 90, 88, 9), 0.5, 0.4))
        self.store.keep_analysis(Path("D:/show/s1/e02.mkv"), 10, 1, "other",
                                 Analysis(30.0, Score(95, 90, 88, 9), 0.5, 0.4))
        self.store.keep_analysis(Path("D:/show/s1/e03.mkv"), 10, 1, "k",
                                 Analysis(None, None, 0.9, 0.0, "too_big"))

        self.assertEqual(self.store.hint(Path("D:/show/s1/e04.mkv"), "k"), 24.0)
        self.assertIsNone(self.store.hint(Path("D:/show/s3/e01.mkv"), "k"))


class WhatWasDoneIsRemembered(Stored):
    def test_entries_come_back_newest_first_with_a_number(self):
        first = self.store.add({"source": "a.mkv", "before": 100, "after": 40})
        second = self.store.add({"source": "b.mkv", "before": 50, "after": 30})

        history = self.store.history()

        self.assertEqual([entry["id"] for entry in history], [second, first])
        self.assertEqual(history[1]["source"], "a.mkv")
        self.assertEqual(history[0]["after"], 30)

    def test_an_entry_can_change(self):
        number = self.store.add({"source": "a.mkv", "undone": False})

        self.store.update(number, undone=True)

        self.assertEqual(self.store.entry(number), {"id": number, "source": "a.mkv", "undone": True})

    def test_an_entry_that_is_not_there(self):
        self.assertIsNone(self.store.entry(99))


class Settings(Stored):
    def test_nothing_was_chosen_yet(self):
        self.assertEqual(self.store.settings(), {})

    def test_what_was_chosen_comes_back(self):
        self.store.save_settings({"target": "max", "min_saving": 0.25, "folders": ["D:/a"]})

        self.assertEqual(self.store.settings(), {"target": "max", "min_saving": 0.25,
                                                 "folders": ["D:/a"]})


class OnDisk(unittest.TestCase):
    def test_everything_is_still_there_the_next_day(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "deep" / "store.db"
            store = Store(path)
            film = a_film(video())
            store.keep_media(film, mtime=5)
            store.add({"source": "a.mkv"})
            store.save_settings({"target": "max"})
            store.close()

            again = Store(path)
            self.addCleanup(again.close)
            self.assertEqual(again.media(film.path, film.size, 5), film)
            self.assertEqual(len(again.history()), 1)
            self.assertEqual(again.settings(), {"target": "max"})
            again.close()

    def test_it_can_be_used_from_any_thread(self):
        store = Store(":memory:")
        self.addCleanup(store.close)
        errors = []

        def work():
            try:
                for n in range(50):
                    store.add({"n": n})
                    store.history()
            except Exception as error:  # noqa: BLE001 - the test wants any failure
                errors.append(error)

        threads = [threading.Thread(target=work) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(errors, [])
        self.assertEqual(len(store.history()), 200)


if __name__ == "__main__":
    unittest.main()
