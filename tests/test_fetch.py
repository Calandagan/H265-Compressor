import hashlib
import io
import re
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path

from h265_compressor.core import fetch
from h265_compressor.core.fetch import Build, FetchFailed

TOP = "ffmpeg-9.1-essentials_build"


def an_archive(*names) -> bytes:
    """A zip laid out as the official builds are, with these files in it."""
    names = names or (f"{TOP}/bin/ffmpeg.exe", f"{TOP}/bin/ffprobe.exe", f"{TOP}/bin/ffplay.exe",
                      f"{TOP}/LICENSE", f"{TOP}/README.txt", f"{TOP}/doc/ffmpeg.html")
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.writestr(name, f"contents of {name}")
    return data.getvalue()


def a_build(data: bytes, places=("https://one.example/ffmpeg.zip",)) -> Build:
    return Build("9.1", tuple(places), hashlib.sha256(data).hexdigest(), len(data))


class Server:
    """Answers each address with these bytes, or fails as an address that cannot be reached."""

    def __init__(self, answers: dict):
        self.answers = answers
        self.asked = []

    def __call__(self, url, timeout):
        self.asked.append(url)
        answer = self.answers.get(url)
        if answer is None:
            raise urllib.error.URLError("no connection")
        return io.BytesIO(answer)


class Fetching(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "ffmpeg"

    def test_ffmpeg_ffprobe_and_their_licence_are_left_in_the_folder(self):
        data = an_archive()
        build = a_build(data)
        told = []

        fetch.fetch(self.folder, build, told=lambda done, total: told.append((done, total)),
                    opener=Server({build.urls[0]: data}))

        self.assertEqual(sorted(path.name for path in self.folder.iterdir()),
                         ["LICENSE", "README.txt", "ffmpeg.exe", "ffprobe.exe"])
        self.assertEqual((self.folder / "ffprobe.exe").read_text(),
                         f"contents of {TOP}/bin/ffprobe.exe")
        self.assertEqual(told[-1], (len(data), len(data)))

    def test_a_file_that_is_not_the_one_expected_is_not_used(self):
        self.folder.mkdir()
        (self.folder / "ffmpeg.exe").write_text("the one there was")
        data = an_archive()
        build = a_build(data)

        with self.assertRaises(FetchFailed):
            fetch.fetch(self.folder, build, opener=Server({build.urls[0]: data + b"changed"}))

        self.assertEqual(sorted(path.name for path in self.folder.iterdir()), ["ffmpeg.exe"])
        self.assertEqual((self.folder / "ffmpeg.exe").read_text(), "the one there was")

    def test_the_second_place_is_tried_when_the_first_cannot_be_reached(self):
        data = an_archive()
        build = a_build(data, ("https://one.example/f.zip", "https://two.example/f.zip"))
        server = Server({"https://two.example/f.zip": data})

        fetch.fetch(self.folder, build, opener=server)

        self.assertEqual(server.asked, list(build.urls))
        self.assertTrue((self.folder / "ffmpeg.exe").is_file())

    def test_when_no_place_can_be_reached_it_says_so(self):
        build = a_build(an_archive())

        with self.assertRaises(FetchFailed) as caught:
            fetch.fetch(self.folder, build, opener=Server({}))

        self.assertEqual(str(caught.exception), "no connection")
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_why_is_said_plainly(self):
        refused = ConnectionRefusedError(10061, "the computer refused the connection")

        self.assertEqual(fetch._why(urllib.error.URLError(refused)), "the computer refused the connection")
        self.assertEqual(fetch._why(urllib.error.HTTPError("https://x", 404, "Not Found", {}, None)),
                         "HTTP 404")
        self.assertEqual(fetch._why(TimeoutError()), "TimeoutError")

    def test_an_archive_without_ffprobe_is_refused(self):
        data = an_archive(f"{TOP}/bin/ffmpeg.exe", f"{TOP}/LICENSE")
        build = a_build(data)

        with self.assertRaises(FetchFailed):
            fetch.fetch(self.folder, build, opener=Server({build.urls[0]: data}))

        self.assertEqual(list(self.folder.iterdir()), [])

    def test_nothing_inside_the_archive_is_written_outside_the_folder(self):
        data = an_archive(f"{TOP}/bin/ffmpeg.exe", f"{TOP}/bin/ffprobe.exe",
                          "../outside.txt", f"{TOP}/bin/../../../outside.exe")
        build = a_build(data)

        fetch.fetch(self.folder, build, opener=Server({build.urls[0]: data}))

        self.assertEqual(sorted(path.name for path in self.folder.parent.iterdir()), ["ffmpeg"])
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()),
                         ["ffmpeg.exe", "ffprobe.exe"])


class TheBuild(unittest.TestCase):
    def test_it_is_an_official_build_with_its_fingerprint(self):
        self.assertTrue(fetch.BUILD.urls)
        for url in fetch.BUILD.urls:
            self.assertRegex(url, r"^https://(github\.com/GyanD/codexffmpeg/|www\.gyan\.dev/)")
        self.assertRegex(fetch.BUILD.sha256, r"^[0-9a-f]{64}$")
        self.assertGreater(fetch.BUILD.size, 50_000_000)
        self.assertTrue(all(re.search(r"essentials_build\.zip$", url) for url in fetch.BUILD.urls))


if __name__ == "__main__":
    unittest.main()
