import os
import tempfile
import threading
import unittest
from pathlib import Path

from h265_compressor.core import fetch, media
from h265_compressor.core.app import App
from h265_compressor.core.process import Control, ToolFailed
from h265_compressor.core.store import Store
from h265_compressor.core.tools import Found
from h265_compressor.i18n import language, set_language
from tests.fakes import FakeTools
from tests.helpers import audio, data, told, video
from tests.test_swap import Bin

SIZE = 100_000
TOOLS = Found("ffmpeg", "ffprobe", "9.0", x265=True, nvenc=False, vmaf=True)


class Running(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.library = self.root / "library"
        self.library.mkdir()
        (self.root / "work").mkdir()
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.tools = FakeTools(self.root / "work")
        self.bin = Bin()
        self.app = self.start()

    def start(self, found=TOOLS, finder=None, fetcher=None):
        control = Control()
        self.tools.control = control
        app = App(self.store, self.tools, self.bin, control=control, found=found,
                  free=lambda folder: 10 ** 12, finder=finder, fetcher=fetcher)
        self.addCleanup(app.close)
        return app

    def add(self, name="e01.mkv", share=0.75, **picture):
        """A file in the library and what ffprobe tells of it."""
        path = self.library / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"o" * SIZE)
        picture.setdefault("bit_rate", str(int(SIZE * 8 / 1440 * share)))
        self.tools.films[path] = media.read(told(video(**picture), audio(1), duration=1440.0),
                                            path, SIZE)
        return path

    def scan(self, recursive=True):
        self.app.scan([str(self.library)], recursive)
        self.assertTrue(self.app.wait_idle(10))

    def items(self):
        return {Path(item["path"]).name: item for item in self.app.changes()["items"]}

    def run_queue(self, *names, action="compress"):
        items = self.items()
        self.app.enqueue([items[name]["id"] for name in names], action)
        self.assertTrue(self.app.wait_idle(10))
        return self.items()


class Scanning(Running):
    def test_the_films_of_a_folder_and_of_the_folders_inside(self):
        self.add("b.mkv")
        self.add("season 1/a.mp4")
        (self.library / "notes.txt").write_text("not a film")
        (self.library / "b.original.mkv").write_bytes(b"x")
        (self.library / "b.mkv.h265tmp").write_bytes(b"x")

        self.scan()

        self.assertEqual([Path(item["path"]).relative_to(self.library).as_posix()
                          for item in self.app.changes()["items"]], ["b.mkv", "season 1/a.mp4"])

    def test_only_the_folder_itself_when_asked(self):
        self.add("b.mkv")
        self.add("season 1/a.mp4")

        self.scan(recursive=False)

        self.assertEqual(list(self.items()), ["b.mkv"])

    def test_what_is_shown_of_each_film(self):
        self.add("b.mkv", codec_name="h264", pix_fmt="yuv420p10le", width=1920, height=1080)

        self.scan()

        item = self.items()["b.mkv"]
        self.assertEqual((item["name"], item["folder"]), ("b.mkv", str(self.library)))
        self.assertEqual((item["size"], item["codec"], item["height"], item["depth"]),
                         (SIZE, "h264", 1080, 10))
        self.assertEqual((item["state"], item["text"]), ("ready", ""))
        self.assertEqual(item["duration"], 1440.0)
        self.assertGreater(item["bitrate"], 0)

    def test_each_film_is_judged_by_the_rules(self):
        self.add("good.mkv")
        self.add("modern.mkv", codec_name="av1")

        self.scan()

        items = self.items()
        self.assertEqual(items["good.mkv"]["state"], "ready")
        self.assertEqual(items["modern.mkv"]["state"], "skip")
        self.assertIn("AV1", items["modern.mkv"]["text"])

    def test_what_would_not_be_kept_is_told_before_compressing(self):
        path = self.library / "e01.mkv"
        path.write_bytes(b"o" * SIZE)
        self.tools.films[path] = media.read(
            told(video(bit_rate="400"), audio(1), data(2), duration=1440.0), path, SIZE)
        self.add("e02.mkv")

        self.scan()
        items = self.items()

        self.assertEqual(items["e01.mkv"]["state"], "ready")
        self.assertIn("data track", items["e01.mkv"]["note"])
        self.assertEqual(items["e02.mkv"]["note"], "")

    def test_a_file_ffprobe_cannot_read(self):
        (self.library / "broken.mkv").write_bytes(b"junk")

        self.scan()

        item = self.items()["broken.mkv"]
        self.assertEqual(item["state"], "failed")
        self.assertIn("read", item["text"])

    def test_a_second_scan_asks_ffprobe_nothing(self):
        self.add("b.mkv")
        self.scan()
        asked = len(self.tools.probed)

        self.scan()

        self.assertEqual(len(self.tools.probed), asked)
        self.assertEqual(self.items()["b.mkv"]["codec"], "h264")

    def test_a_file_that_changed_is_asked_again(self):
        path = self.add("b.mkv")
        self.scan()
        asked = len(self.tools.probed)
        path.write_bytes(b"o" * (SIZE + 1))

        self.scan()

        self.assertEqual(len(self.tools.probed), asked + 1)

    def test_what_was_measured_another_day_is_shown_again(self):
        self.add("b.mkv")
        self.scan()
        self.run_queue("b.mkv", action="measure")

        self.scan()

        item = self.items()["b.mkv"]
        self.assertEqual(item["quality"], 24)
        self.assertGreater(item["saving"], 0.4)
        self.assertEqual([one["quality"] for one in item["tries"]], sorted(self.tools.tried))

    def test_the_films_are_listed_before_they_are_read(self):
        self.add("e01.mkv")
        first = self.app.changes()
        reading, go, probe = threading.Event(), threading.Event(), self.tools.probe

        def slow(path):
            reading.set()
            go.wait(10)
            return probe(path)

        self.tools.probe = slow
        self.app.scan([str(self.library)])
        self.assertTrue(reading.wait(10))
        told = self.app.changes(since=first["version"],
                                generation=self.app.changes()["generation"])
        go.set()
        self.assertTrue(self.app.wait_idle(10))

        self.assertEqual([(item["name"], item["state"]) for item in told["items"]],
                         [("e01.mkv", "new")])
        self.assertEqual(self.items()["e01.mkv"]["state"], "ready")

    def test_what_an_interrupted_day_left_behind_is_told_and_not_listed(self):
        self.add("e01.mkv")
        (self.library / "e01.mkv.h265tmp").write_bytes(b"half a film")

        self.scan()

        self.assertEqual(list(self.items()), ["e01.mkv"])
        self.assertIn("e01.mkv.h265tmp", self.app.changes()["status"]["note"])
        self.assertTrue((self.library / "e01.mkv.h265tmp").exists())

    def test_a_film_inside_two_of_the_folders_is_listed_once(self):
        self.add("season 1/a.mkv")

        self.app.scan([str(self.library), str(self.library / "season 1"),
                       str(self.library).upper() + os.sep], True)
        self.assertTrue(self.app.wait_idle(10))

        self.assertEqual(len(self.app.changes()["items"]), 1)

    def test_the_originals_kept_in_a_folder_of_their_own_are_not_films(self):
        self.add("a.mkv")
        self.add("originales/b.mkv")
        self.app.change_settings({"backup_folder": str(self.library / "originales"),
                                  "keep": "folder"})

        self.scan()

        self.assertEqual(list(self.items()), ["a.mkv"])
        self.assertIn("1 original kept in", self.app.changes()["status"]["note"])

    def test_a_film_that_only_looks_like_a_kept_original_is_listed_and_not_touched(self):
        self.add("Cut.original.mkv")

        self.scan()

        self.assertEqual(list(self.items()), ["Cut.original.mkv"])
        self.assertEqual(self.app.changes()["status"]["note"], "")

    def test_an_original_an_exchange_left_without_its_name_gets_it_back(self):
        path = self.add("e01.mkv")
        path.rename(self.library / "e01.original.mkv")
        (self.library / "e01.mkv.h265tmp").write_bytes(b"half a film")

        self.scan()

        self.assertEqual(list(self.items()), ["e01.mkv"])
        self.assertEqual(path.read_bytes(), b"o" * SIZE)
        self.assertFalse((self.library / "e01.original.mkv").exists())
        self.assertIn("e01.mkv", self.app.changes()["status"]["note"])
        self.assertEqual(self.items()["e01.mkv"]["state"], "ready")

    def test_it_is_busy_only_while_there_is_something_going_on(self):
        self.add("e01.mkv")
        self.scan()
        self.tools.gate = threading.Event()
        before = self.app.busy

        self.app.enqueue([self.items()["e01.mkv"]["id"]])
        self.assertTrue(self.tools.started.wait(10))
        during = self.app.busy
        self.tools.gate.set()
        self.assertTrue(self.app.wait_idle(10))

        self.assertEqual((before, during, self.app.busy), (False, True, False))

    def test_a_folder_that_is_not_there_is_told(self):
        self.app.scan([str(self.root / "nowhere")], True)
        self.assertTrue(self.app.wait_idle(10))

        told = self.app.changes()
        self.assertEqual(told["items"], [])
        self.assertIn("nowhere", told["status"]["note"])

    def test_the_folders_scanned_are_remembered(self):
        self.scan(recursive=False)

        self.assertEqual(self.app.settings()["folders"], [str(self.library)])
        self.assertFalse(self.app.settings()["recursive"])


class WithoutFfmpeg(Running):
    def test_no_file_is_blamed_when_there_is_no_ffprobe_to_read_it(self):
        self.app = self.start(Found())
        self.add("a.mkv")

        self.scan()

        told = self.app.changes()
        self.assertEqual(told["items"], [])
        self.assertEqual(self.tools.probed, [])
        self.assertFalse(told["status"]["usable"])
        self.assertEqual(told["status"]["problem"], "missing")

    def test_an_ffmpeg_put_in_place_after_starting_is_found_when_scanning(self):
        self.app = self.start(Found(), finder=lambda: TOOLS)
        path = self.add("a.mkv")

        self.scan()

        told = self.app.changes()
        self.assertTrue(told["status"]["usable"])
        self.assertEqual(told["status"]["problem"], "")
        self.assertEqual(self.tools.probed, [path])
        self.assertNotEqual(self.items()["a.mkv"]["reason"], "unreadable")

    def test_the_files_are_still_read_by_an_ffmpeg_that_cannot_compress(self):
        self.app = self.start(Found("ffmpeg", "ffprobe", "9.0", x265=True, vmaf=False))
        path = self.add("a.mkv")

        self.scan()

        told = self.app.changes()
        self.assertEqual(told["status"]["problem"], "lacks")
        self.assertEqual(self.tools.probed, [path])


class DownloadingFfmpeg(Running):
    def setUp(self):
        super().setUp()
        self.fetched = False
        self.gate = None  # an Event the download waits for, to be seen half way

    def fetcher(self, told):
        told(30, 100)
        if self.gate is not None:
            self.gate.wait(10)
        told(100, 100)
        self.fetched = True

    def finder(self):
        return TOOLS if self.fetched else Found()

    def start_without_ffmpeg(self, fetcher="mine"):
        self.app = self.start(Found(), finder=self.finder,
                              fetcher=self.fetcher if fetcher == "mine" else fetcher)
        return self.app

    def test_it_is_downloaded_when_asked_and_the_folders_are_scanned(self):
        self.start_without_ffmpeg()
        path = self.add("a.mkv")
        self.scan()

        self.app.fetch_ffmpeg()
        self.assertTrue(self.app.wait_idle(10))

        status = self.app.changes()["status"]
        self.assertTrue(status["usable"])
        self.assertIsNone(status["fetch"])
        self.assertEqual(self.tools.probed, [path])
        self.assertEqual(list(self.items()), ["a.mkv"])

    def test_how_far_it_has_got_is_told_and_it_keeps_the_program_busy(self):
        self.gate = threading.Event()
        self.start_without_ffmpeg()

        self.app.fetch_ffmpeg()
        for _ in range(100):
            fetching = self.app.changes()["status"]["fetch"]
            if fetching and fetching["done"]:
                break
            threading.Event().wait(0.02)

        self.assertEqual(fetching, {"running": True, "done": 30, "total": 100, "error": ""})
        self.assertTrue(self.app.busy)
        self.gate.set()
        self.assertTrue(self.app.wait_idle(10))
        self.assertFalse(self.app.busy)

    def test_a_download_that_fails_says_why_and_can_be_tried_again(self):
        def no_connection(told):
            raise fetch.FetchFailed("no connection")

        self.start_without_ffmpeg(fetcher=no_connection)
        self.app.fetch_ffmpeg()
        self.assertTrue(self.app.wait_idle(10))

        status = self.app.changes()["status"]
        self.assertFalse(status["usable"])
        self.assertFalse(status["fetch"]["running"])
        self.assertIn("no connection", status["fetch"]["error"])

        self.app._fetcher = self.fetcher
        self.app.fetch_ffmpeg()
        self.assertTrue(self.app.wait_idle(10))
        self.assertTrue(self.app.changes()["status"]["usable"])

    def test_a_download_that_does_not_work_here_is_told(self):
        def downloaded(told):
            pass  # and the finder still finds nothing that works

        self.start_without_ffmpeg(fetcher=downloaded)
        self.app.fetch_ffmpeg()
        self.assertTrue(self.app.wait_idle(10))

        fetching = self.app.changes()["status"]["fetch"]
        self.assertFalse(fetching["running"])
        self.assertTrue(fetching["error"])

    def test_the_page_knows_whether_and_how_much_it_can_download(self):
        self.start_without_ffmpeg()
        self.assertEqual(self.app.changes()["status"]["fetch_size"], fetch.BUILD.size)

        self.start_without_ffmpeg(fetcher=None)
        self.app.fetch_ffmpeg()
        status = self.app.changes()["status"]
        self.assertEqual(status["fetch_size"], 0)
        self.assertIsNone(status["fetch"])


class Working(Running):
    def test_a_queued_film_is_compressed(self):
        path = self.add("b.mkv")
        self.scan()

        item = self.run_queue("b.mkv")["b.mkv"]

        self.assertEqual(item["state"], "done")
        self.assertEqual(path.read_bytes()[:1], b"n")
        self.assertEqual(item["after"], path.stat().st_size)
        self.assertAlmostEqual(item["saving"], 1 - item["after"] / SIZE)
        self.assertEqual((item["quality"], round(item["vmaf"], 1)), (24, 95.4))
        self.assertFalse(self.app.changes()["status"]["running"])

    def test_only_measuring_touches_nothing(self):
        path = self.add("b.mkv")
        self.scan()

        item = self.run_queue("b.mkv", action="measure")["b.mkv"]

        self.assertEqual(item["state"], "ready")
        self.assertEqual(item["quality"], 24)
        self.assertAlmostEqual(item["saving"], 0.75 * (1 - self.tools.ratio(24)), 2)
        self.assertIn("%", item["text"])
        self.assertEqual(path.read_bytes(), b"o" * SIZE)
        self.assertEqual(self.tools.encoded, [])

    def test_every_number_tried_is_told_with_what_it_would_save(self):
        self.tools.crossing, self.tools.slope = 26.5, 1.6  # steep: the first guess goes too far

        def scored(number):
            return min(100, 95 + 1.6 * (26.5 - number))

        self.add("b.mkv")
        self.scan()
        self.assertEqual(self.items()["b.mkv"]["tries"], [])

        item = self.run_queue("b.mkv", action="measure")["b.mkv"]

        tries = item["tries"]
        self.assertEqual([one["quality"] for one in tries], sorted(self.tools.tried))
        for one in tries:
            self.assertAlmostEqual(one["saving"], 0.75 * (1 - self.tools.ratio(one["quality"])), 2)
            self.assertAlmostEqual(one["margin"], scored(one["quality"]) - 95, 2)
        self.assertEqual(max(one["quality"] for one in tries if one["margin"] >= 0), item["quality"])
        self.assertLess(tries[-1]["margin"], 0)
        self.assertAlmostEqual(item["low"], scored(item["quality"]), 2)
        self.assertEqual(item["by"], "x265/slow")

    def test_a_film_tells_who_measured_it_when_the_card_was_asked(self):
        self.app = self.start(Found("ffmpeg", "ffprobe", "9.0", x265=True, nvenc=True, vmaf=True))
        self.app.change_settings({"mode": "gpu"})
        self.add("b.mkv")
        self.scan()
        self.assertEqual(self.items()["b.mkv"]["by"], "")

        item = self.run_queue("b.mkv", action="measure")["b.mkv"]

        self.assertEqual(item["by"], "nvenc/p7")

    def test_a_film_that_is_not_worth_it_says_why(self):
        self.tools.crossing, self.tools.size_at_20 = 20.5, 0.95
        self.add("b.mkv", share=0.9)
        self.scan()

        for action in ("measure", "compress"):
            with self.subTest(action):
                item = self.run_queue("b.mkv", action=action)["b.mkv"]

                self.assertEqual((item["state"], item["reason"]), ("skip", "too_big"))
                self.assertIn("%", item["text"])
                self.assertTrue(item["tries"])
                self.assertEqual(self.tools.encoded, [])

    def test_a_film_left_as_it_was_while_compressing_tells_what_was_tried(self):
        self.tools.crossing, self.tools.size_at_20 = 20.5, 0.95
        self.add("b.mkv", share=0.9)
        self.scan()

        item = self.run_queue("b.mkv")["b.mkv"]

        self.assertEqual(item["state"], "skip")
        self.assertEqual([one["quality"] for one in item["tries"]], sorted(self.tools.tried))

    def test_films_are_taken_in_the_order_they_were_queued(self):
        for name in ("a.mkv", "b.mkv", "c.mkv"):
            self.add(name)
        self.scan()

        self.run_queue("c.mkv", "a.mkv", "b.mkv")

        self.assertEqual([source.name for source, _o, _q, _m in self.tools.encoded],
                         ["c.mkv", "a.mkv", "b.mkv"])

    def test_a_compressed_film_is_shown_as_what_it_now_is(self):
        self.add("e01.mkv")
        self.scan()

        film = self.run_queue("e01.mkv")["e01.mkv"]
        probed = len(self.tools.probed)
        self.scan()
        again = self.items()["e01.mkv"]

        self.assertEqual((film["codec"], film["depth"]), ("hevc", 10))
        self.assertEqual((film["size"], film["after"] < SIZE), (SIZE, True))
        self.assertEqual((again["state"], again["reason"], again["size"]),
                         ("skip", "ours", film["after"]))
        self.assertEqual(len(self.tools.probed), probed)  # remembered: no need to ask again

    def test_the_films_waiting_are_told_in_their_order(self):
        for name in ("e01.mkv", "e02.mkv", "e03.mkv"):
            self.add(name)
        self.scan()
        self.tools.gate = threading.Event()
        items = self.items()

        self.app.enqueue([items[name]["id"] for name in ("e03.mkv", "e01.mkv", "e02.mkv")])
        self.assertTrue(self.tools.started.wait(10))
        status = self.app.changes()["status"]
        self.tools.gate.set()
        self.assertTrue(self.app.wait_idle(10))

        self.assertEqual(status["waiting"], [items["e01.mkv"]["id"], items["e02.mkv"]["id"]])
        self.assertEqual(status["queue"], 2)

    def test_a_failure_is_shown_and_the_next_film_goes_on(self):
        self.add("a.mkv")
        self.add("b.mkv")
        self.scan()
        encode = self.tools.encode

        def failing(film, *args, **more):
            if film.path.name == "a.mkv":
                raise ToolFailed(1, "Conversion failed!")
            return encode(film, *args, **more)
        self.tools.encode = failing

        items = self.run_queue("a.mkv", "b.mkv")

        self.assertEqual(items["a.mkv"]["state"], "failed")
        self.assertIn("Conversion failed!", items["a.mkv"]["text"])
        self.assertEqual(items["b.mkv"]["state"], "done")

    def test_only_films_that_can_be_compressed_are_queued(self):
        self.add("modern.mkv", codec_name="av1")
        self.scan()

        items = self.run_queue("modern.mkv")

        self.assertEqual(items["modern.mkv"]["state"], "skip")
        self.assertEqual(self.tools.cuts, [])

    def test_while_a_film_is_encoded_it_is_told_how_far_it_is(self):
        self.tools.gate = threading.Event()
        self.add("a.mkv")
        self.add("b.mkv")
        self.scan()
        items = self.items()
        self.app.enqueue([items["a.mkv"]["id"], items["b.mkv"]["id"]], "compress")
        self.assertTrue(self.tools.started.wait(10))

        told = self.app.changes()

        live = told["status"]["live"]
        self.assertEqual((live["id"], live["stage"], live["done"]), (items["a.mkv"]["id"], "encode", 0.5))
        self.assertIn("fps", live["text"])
        self.assertTrue(told["status"]["running"])
        self.assertEqual(told["status"]["queue"], 1)
        states = {Path(item["path"]).name: item["state"] for item in told["items"]}
        self.assertEqual(states, {"a.mkv": "working", "b.mkv": "queued"})
        self.tools.gate.set()
        self.assertTrue(self.app.wait_idle(10))

    def test_stopping_now_leaves_every_film_as_it_was(self):
        self.tools.gate = threading.Event()
        first = self.add("a.mkv")
        self.add("b.mkv")
        self.scan()
        items = self.items()
        self.app.enqueue([items["a.mkv"]["id"], items["b.mkv"]["id"]], "compress")
        self.assertTrue(self.tools.started.wait(10))

        self.app.stop(now=True)
        self.assertTrue(self.app.wait_idle(10))

        states = {name: item["state"] for name, item in self.items().items()}
        self.assertEqual(states, {"a.mkv": "ready", "b.mkv": "ready"})
        self.assertEqual(first.read_bytes(), b"o" * SIZE)
        self.assertEqual(sorted(path.name for path in self.library.iterdir()), ["a.mkv", "b.mkv"])
        self.assertIsNone(self.app.changes()["status"]["live"])

    def test_after_stopping_it_can_work_again(self):
        self.tools.gate = threading.Event()
        self.add("a.mkv")
        self.scan()
        self.app.enqueue([self.items()["a.mkv"]["id"]], "compress")
        self.assertTrue(self.tools.started.wait(10))
        self.app.stop(now=True)
        self.assertTrue(self.app.wait_idle(10))
        self.tools.gate = None

        item = self.run_queue("a.mkv")["a.mkv"]

        self.assertEqual(item["state"], "done")

    def test_stopping_after_the_current_film_finishes_it_and_leaves_the_rest(self):
        self.tools.gate = threading.Event()
        self.add("a.mkv")
        self.add("b.mkv")
        self.scan()
        items = self.items()
        self.app.enqueue([items["a.mkv"]["id"], items["b.mkv"]["id"]], "compress")
        self.assertTrue(self.tools.started.wait(10))

        self.app.stop(now=False)
        self.tools.gate.set()
        self.assertTrue(self.app.wait_idle(10))

        states = {name: item["state"] for name, item in self.items().items()}
        self.assertEqual(states, {"a.mkv": "done", "b.mkv": "ready"})

    def test_a_stop_that_comes_when_the_film_is_already_being_exchanged_still_counts(self):
        self.add("a.mkv")
        self.add("b.mkv")
        self.scan()
        items = self.items()
        take = self.app.engine.trash

        def stop_and_take(path):  # the stop arrives after the last ffmpeg has ended
            self.app.stop(now=True)
            take(path)

        self.app.engine.trash = stop_and_take
        self.app.enqueue([items["a.mkv"]["id"], items["b.mkv"]["id"]], "compress")
        self.assertTrue(self.app.wait_idle(10))

        states = {name: item["state"] for name, item in self.items().items()}
        self.assertEqual(states, {"a.mkv": "done", "b.mkv": "ready"})
        self.assertEqual([source.name for source, _o, _q, _m in self.tools.encoded], ["a.mkv"])

    def test_a_film_can_leave_the_queue(self):
        self.tools.gate = threading.Event()
        for name in ("a.mkv", "b.mkv", "c.mkv"):
            self.add(name)
        self.scan()
        items = self.items()
        self.app.enqueue([items[name]["id"] for name in ("a.mkv", "b.mkv", "c.mkv")], "compress")
        self.assertTrue(self.tools.started.wait(10))

        self.app.dequeue([items["c.mkv"]["id"], items["a.mkv"]["id"]])
        self.tools.gate.set()
        self.assertTrue(self.app.wait_idle(10))

        states = {name: item["state"] for name, item in self.items().items()}
        self.assertEqual(states, {"a.mkv": "done", "b.mkv": "done", "c.mkv": "ready"})

    def test_pausing_and_resuming(self):
        self.app.pause()
        self.assertTrue(self.app.changes()["status"]["paused"])
        self.assertTrue(self.tools.control.paused)

        self.app.resume()
        self.assertFalse(self.app.changes()["status"]["paused"])
        self.assertFalse(self.tools.control.paused)


class TheSettings(Running):
    def test_what_a_new_person_starts_with(self):
        settings = self.app.settings()

        self.assertEqual((settings["mode"], settings["cpu_preset"], settings["level"]),
                         ("cpu", "slow", "transparent"))
        self.assertEqual((settings["min_saving"], settings["keep"]), (20, "trash"))
        self.assertEqual((settings["skip_source_hevc"], settings["skip_hdr"],
                          settings["low_priority"], settings["language"]),
                         (True, True, True, "en"))

    def test_a_change_is_still_there_the_next_day(self):
        self.app.change_settings({"level": "max", "min_saving": 35, "keep": "keep"})

        again = self.start()

        self.assertEqual((again.settings()["level"], again.settings()["min_saving"],
                          again.settings()["keep"]), ("max", 35, "keep"))

    def test_what_an_earlier_version_saved_about_hevc_does_not_count(self):
        # It wrote "skip_hevc": false on its own, when no was what a new person
        # started with and nothing else kept an already recompressed film away.
        earlier = {name: value for name, value in self.app.settings().items()
                   if name != "skip_source_hevc"}
        self.store.save_settings({**earlier, "skip_hevc": False, "min_saving": 35})

        again = self.start()

        self.assertIs(again.settings()["skip_source_hevc"], True)
        self.assertNotIn("skip_hevc", again.settings())
        self.assertEqual(again.settings()["min_saving"], 35)

    def test_values_that_mean_nothing_are_not_taken(self):
        self.app.change_settings({"level": "ultra", "min_saving": "lots", "keep": "burn",
                                  "mode": "quantum", "cpu_preset": "warp", "nonsense": 1,
                                  "skip_source_hevc": "no"})

        settings = self.app.settings()
        self.assertEqual((settings["level"], settings["min_saving"], settings["keep"],
                          settings["mode"], settings["cpu_preset"]),
                         ("transparent", 20, "trash", "cpu", "slow"))
        self.assertNotIn("nonsense", settings)
        self.assertIs(settings["skip_source_hevc"], True)

    def test_the_language_is_english_unless_spanish_is_chosen(self):
        self.addCleanup(set_language, "en")

        self.assertEqual(self.app.settings()["language"], "en")
        self.assertEqual(self.app.change_settings({"language": "fr"})["language"], "en")
        self.assertEqual(self.app.change_settings({"language": 1})["language"], "en")
        self.assertEqual(self.app.change_settings({"language": "es"})["language"], "es")
        self.assertEqual(self.start().settings()["language"], "es")  # the next day too

    def test_settings_saved_before_there_was_a_language_are_in_english(self):
        earlier = {name: value for name, value in self.app.settings().items()
                   if name != "language"}
        self.store.save_settings({**earlier, "min_saving": 35})

        again = self.start()

        self.assertEqual((again.settings()["language"], again.settings()["min_saving"]),
                         ("en", 35))
        self.assertEqual(language(), "en")

    def test_in_spanish_the_program_speaks_spanish(self):
        self.addCleanup(set_language, "en")
        self.add("modern.mkv", codec_name="av1")
        self.scan()
        self.assertEqual(self.items()["modern.mkv"]["text"],
                         "It already uses a more efficient codec (AV1)")

        self.app.change_settings({"language": "es"})

        self.assertEqual(language(), "es")
        self.assertEqual(self.items()["modern.mkv"]["text"], "Ya usa un códec más eficiente (AV1)")
        self.app.scan([str(self.root / "nowhere")])
        self.assertTrue(self.app.wait_idle(10))
        self.assertIn("No existe la carpeta", self.app.changes()["status"]["note"])

    def test_the_saving_asked_stays_within_reason(self):
        self.assertEqual(self.app.change_settings({"min_saving": 500})["min_saving"], 90)
        self.assertEqual(self.app.change_settings({"min_saving": -3})["min_saving"], 0)

    def test_originals_only_go_to_a_folder_that_was_given(self):
        self.assertEqual(self.app.change_settings({"keep": "folder"})["keep"], "trash")
        changed = self.app.change_settings({"keep": "folder", "backup_folder": str(self.root)})
        self.assertEqual(changed["keep"], "folder")

    def test_they_become_the_way_films_are_compressed(self):
        self.app.change_settings({"level": "max", "min_saving": 35, "keep": "keep",
                                  "cpu_preset": "medium", "skip_source_hevc": False})

        options = self.app.options()

        self.assertEqual((options.encoder.kind, options.encoder.preset), ("x265", "medium"))
        self.assertEqual((options.level, options.min_saving, options.keep), ("max", 0.35, "keep"))
        self.assertFalse(options.rules.skip_hevc)

    def test_the_card_is_used_only_if_this_computer_has_one_that_works(self):
        self.app.change_settings({"mode": "gpu"})
        self.assertEqual(self.app.options().encoder.kind, "x265")

        with_card = self.start(Found("ffmpeg", "ffprobe", "9.0", x265=True, nvenc=True, vmaf=True))
        self.assertEqual((with_card.options().encoder.kind, with_card.options().encoder.preset),
                         ("nvenc", "p7"))

    def test_changing_the_rules_judges_the_films_again(self):
        self.add("b.mkv", codec_name="hevc")
        self.scan()
        self.assertEqual(self.items()["b.mkv"]["state"], "skip")

        self.app.change_settings({"skip_source_hevc": False})
        self.assertEqual(self.items()["b.mkv"]["state"], "ready")

        self.app.change_settings({"skip_source_hevc": True})
        self.assertEqual(self.items()["b.mkv"]["state"], "skip")

    def test_the_tools_found_are_told(self):
        tools = self.app.changes()["status"]["tools"]

        self.assertEqual((tools["version"], tools["x265"], tools["nvenc"], tools["vmaf"]),
                         ("9.0", True, False, True))


class WhatChanged(Running):
    def test_only_what_changed_since_the_last_time(self):
        self.add("a.mkv")
        self.add("b.mkv")
        self.scan()
        first = self.app.changes()
        self.assertEqual(len(first["items"]), 2)

        nothing = self.app.changes(first["version"], first["generation"])
        self.assertEqual(nothing["items"], [])
        self.assertEqual(nothing["version"], first["version"])

        self.app.enqueue([first["items"][0]["id"]], "measure")
        self.assertTrue(self.app.wait_idle(10))
        later = self.app.changes(first["version"], first["generation"])
        self.assertEqual([item["id"] for item in later["items"]], [first["items"][0]["id"]])
        self.assertGreater(later["version"], first["version"])

    def test_a_new_scan_starts_from_nothing(self):
        self.add("a.mkv")
        self.scan()
        first = self.app.changes()

        self.scan()

        later = self.app.changes(first["version"], first["generation"])
        self.assertGreater(later["generation"], first["generation"])
        self.assertEqual(len(later["items"]), 1)

    def test_it_waits_for_something_to_happen(self):
        self.add("a.mkv")
        self.scan()
        first = self.app.changes()
        got = []
        waiting = threading.Thread(
            target=lambda: got.append(self.app.changes(first["version"], first["generation"], 10)))
        waiting.start()

        self.app.pause()
        waiting.join(5)

        self.assertFalse(waiting.is_alive())
        self.assertTrue(got[0]["status"]["paused"])

    def test_it_does_not_wait_for_ever(self):
        first = self.app.changes()

        again = self.app.changes(first["version"], first["generation"], 0.05)

        self.assertEqual(again["version"], first["version"])


class TheHistory(Running):
    def test_what_was_done_and_how_to_undo_it(self):
        path = self.add("b.mkv")
        self.scan()
        self.app.change_settings({"keep": "keep"})
        self.run_queue("b.mkv")

        history = self.app.history()
        self.assertEqual(len(history), 1)
        self.assertEqual((history[0]["source"], history[0]["before"]), (str(path), SIZE))
        self.assertTrue(history[0]["can_undo"])

        self.app.undo(history[0]["id"])

        self.assertEqual(path.read_bytes(), b"o" * SIZE)
        self.assertFalse(self.app.history()[0]["can_undo"])
        self.assertTrue(self.app.history()[0]["undone"])

    def test_a_film_put_back_is_shown_as_what_it_is_again(self):
        self.add("b.mkv")
        self.scan()
        self.app.change_settings({"keep": "keep"})
        self.assertEqual(self.run_queue("b.mkv")["b.mkv"]["codec"], "hevc")

        note = self.app.undo(self.app.history()[0]["id"])

        item = self.items()["b.mkv"]
        self.assertEqual((item["state"], item["codec"], item["size"], item["after"]),
                         ("ready", "h264", SIZE, None))
        self.assertEqual(note, "")

    def test_also_when_it_was_compressed_another_day(self):
        self.add("b.mkv")
        self.scan()
        self.app.change_settings({"keep": "keep"})
        self.run_queue("b.mkv")
        self.scan()  # another day: the list is made again
        self.assertEqual(self.items()["b.mkv"]["reason"], "ours")

        self.app.undo(self.app.history()[0]["id"])

        item = self.items()["b.mkv"]
        self.assertEqual((item["state"], item["codec"], item["size"]), ("ready", "h264", SIZE))

    def test_what_could_not_be_tidied_when_putting_it_back_is_told(self):
        self.add("b.mkv")
        self.scan()
        self.app.change_settings({"keep": "keep"})
        self.run_queue("b.mkv")
        self.bin.broken = True

        self.assertIn("Recycle Bin", self.app.undo(self.app.history()[0]["id"]))

    def test_an_original_that_went_to_the_bin_cannot_be_put_back_from_here(self):
        self.add("b.mkv")
        self.scan()
        self.run_queue("b.mkv")

        self.assertFalse(self.app.history()[0]["can_undo"])
        with self.assertRaises(ValueError):
            self.app.undo(self.app.history()[0]["id"])


if __name__ == "__main__":
    unittest.main()
