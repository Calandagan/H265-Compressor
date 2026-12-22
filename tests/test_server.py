import http.client
import json
import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from h265_compressor.i18n import set_language
from h265_compressor.web import server as web
from h265_compressor.web.server import Server
from tests.test_app import Running

TOKEN = "s3cret"


class Serving(Running):
    def setUp(self):
        super().setUp()
        self.static = self.root / "static"
        self.static.mkdir()
        (self.static / "index.html").write_text(
            '<html lang="{{lang}}"><meta name="token" content="{{token}}">'
            '<script src="/static/app.js"></script></html>', encoding="utf-8")
        (self.static / "app.js").write_text("// the page", encoding="utf-8")
        (self.root / "secret.txt").write_text("not for the page", encoding="utf-8")
        self.server = Server(self.app, self.static, token=TOKEN)
        self.server.start()
        self.addCleanup(self.server.close)

    def ask(self, path, body=None, token=TOKEN, headers=None):
        """What the server answers: (status, content type, the text or the JSON told)."""
        request = urllib.request.Request(
            self.server.address.rstrip("/") + path,
            data=None if body is None else json.dumps(body).encode("utf-8"),
            headers={"X-Token": token, **(headers or {})}, method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:
                status, kind, text = answer.status, answer.headers["Content-Type"], answer.read()
        except urllib.error.HTTPError as error:
            status, kind, text = error.code, error.headers["Content-Type"], error.read()
        text = text.decode("utf-8")
        return status, kind, json.loads(text) if kind.startswith("application/json") else text

    def films(self):
        return {item["name"]: item for item in self.ask("/api/changes")[2]["items"]}


class ThePage(Serving):
    def test_it_listens_only_to_this_computer(self):
        self.assertRegex(self.server.address, r"^http://127\.0\.0\.1:\d+/$")

    def test_the_page_carries_the_key_of_the_api(self):
        status, kind, text = self.ask("/", token="")

        self.assertEqual((status, kind), (200, "text/html; charset=utf-8"))
        self.assertIn(f'content="{TOKEN}"', text)

    def test_the_files_of_the_page(self):
        status, kind, text = self.ask("/static/app.js", token="")

        self.assertEqual((status, text), (200, "// the page"))
        self.assertTrue(kind.startswith("text/javascript"))

    def test_nothing_outside_the_folder_of_the_page_is_given(self):
        for path in ("/static/../secret.txt", "/static/..%2Fsecret.txt", "/static/nothing.js",
                     "/secret.txt"):
            self.assertEqual(self.ask(path)[0], 404, path)

    def test_the_page_comes_in_the_language_of_the_settings(self):
        self.addCleanup(set_language, "en")

        self.assertIn('<html lang="en">', self.ask("/", token="")[2])
        self.app.change_settings({"language": "es"})
        self.assertIn('<html lang="es">', self.ask("/", token="")[2])

    def test_a_refusal_is_said_in_the_language_of_the_settings(self):
        self.addCleanup(set_language, "en")

        self.assertEqual(self.ask("/api/nothing")[2], {"error": "Not found"})
        self.app.change_settings({"language": "es"})
        self.assertEqual(self.ask("/api/nothing")[2], {"error": "No existe"})

    def test_the_real_page_is_complete(self):
        page = (web.STATIC / "index.html").read_text(encoding="utf-8")

        self.assertIn("{{token}}", page)
        self.assertIn('<html lang="{{lang}}">', page)
        for name in ("i18n.js", "app.js", "app.css"):
            self.assertIn(f"/static/{name}", page)
            self.assertTrue((web.STATIC / name).is_file(), name)

    def test_the_real_page_and_everything_it_asks_for_are_served(self):
        real = Server(self.app, token=TOKEN)
        real.start()
        self.addCleanup(real.close)

        def fetch(path):
            with urllib.request.urlopen(real.address.rstrip("/") + path, timeout=10) as answer:
                return answer.status, answer.read().decode("utf-8")

        status, page = fetch("/")
        wanted = re.findall(r'(?:src|href)="(/static/[^"]+)"', page)

        self.assertEqual(status, 200)
        self.assertIn('<html lang="en">', page)
        self.assertNotIn("{{", page)
        self.assertEqual(sorted(wanted), ["/static/app.css", "/static/app.js",
                                          "/static/i18n.js", "/static/icon.svg"])
        for path in wanted:
            self.assertEqual(fetch(path)[0], 200, path)


class WhoMayAsk(Serving):
    def test_not_without_the_key(self):
        self.assertEqual(self.ask("/api/changes", token="")[0], 403)
        self.assertEqual(self.ask("/api/changes", token="guess")[0], 403)
        self.assertEqual(self.ask("/api/scan", {"folders": [str(self.library)]}, token="")[0], 403)

    def test_not_under_another_name(self):
        """A page of the internet that makes its name point here must be refused."""
        port = int(self.server.address.rsplit(":", 1)[1].rstrip("/"))
        for path in ("/", "/api/changes"):
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            self.addCleanup(connection.close)
            connection.request("GET", path, headers={"Host": "evil.example", "X-Token": TOKEN})
            self.assertEqual(connection.getresponse().status, 403, path)

    def test_not_from_another_page(self):
        answer = self.ask("/api/changes", headers={"Origin": "https://evil.example"})

        self.assertEqual(answer[0], 403)

    def test_its_own_page_may(self):
        answer = self.ask("/api/changes", headers={"Origin": self.server.address.rstrip("/")})

        self.assertEqual(answer[0], 200)


class TheApi(Serving):
    def test_scanning_and_seeing_the_films(self):
        self.add("e01.mkv")
        self.add("e02.mkv", codec_name="av1")

        status, _kind, told = self.ask("/api/scan", {"folders": [str(self.library)]})
        self.assertTrue(self.app.wait_idle(10))
        films = self.films()

        self.assertEqual((status, told), (200, {"ok": True}))
        self.assertEqual({name: film["state"] for name, film in films.items()},
                         {"e01.mkv": "ready", "e02.mkv": "skip"})

    def test_ffmpeg_is_downloaded_when_asked(self):
        asked = []
        self.app.fetch_ffmpeg = lambda: asked.append(True)

        status, _kind, told = self.ask("/api/fetch-ffmpeg", {})

        self.assertEqual((status, told, asked), (200, {"ok": True}, [True]))

    def test_only_what_is_new_is_told(self):
        self.add("e01.mkv")
        self.scan()
        first = self.ask("/api/changes")[2]

        again = self.ask(f"/api/changes?since={first['version']}"
                         f"&generation={first['generation']}")[2]

        self.assertEqual(len(first["items"]), 1)
        self.assertEqual(again["items"], [])
        self.assertIn("tools", again["status"])

    def test_compressing_a_film(self):
        self.add("e01.mkv")
        self.scan()

        status = self.ask("/api/enqueue", {"ids": [self.films()["e01.mkv"]["id"]],
                                           "action": "compress"})[0]
        self.assertTrue(self.app.wait_idle(10))

        self.assertEqual(status, 200)
        self.assertEqual(self.films()["e01.mkv"]["state"], "done")

    def test_a_film_leaves_the_queue_and_the_queue_is_stopped(self):
        self.add("e01.mkv")
        self.scan()
        self.app.pause()
        number = self.films()["e01.mkv"]["id"]

        for path, body in (("/api/dequeue", {"ids": [number]}), ("/api/control", {"do": "resume"}),
                           ("/api/control", {"do": "pause"}), ("/api/control", {"do": "stop"}),
                           ("/api/control", {"do": "stop_after"})):
            self.assertEqual(self.ask(path, body)[0], 200, path)
        self.assertEqual(self.ask("/api/control", {"do": "explode"})[0], 400)

    def test_the_settings(self):
        before = self.ask("/api/settings")[2]

        status, _kind, after = self.ask("/api/settings", {"level": "max", "min_saving": 30})

        self.assertEqual(before["level"], "transparent")
        self.assertEqual((status, after["level"], after["min_saving"]), (200, "max", 30))
        self.assertEqual(self.app.settings()["level"], "max")

    def test_the_history_and_an_undo_that_cannot_be(self):
        self.add("e01.mkv")
        self.scan()
        self.run_queue("e01.mkv")

        history = self.ask("/api/history")[2]
        status, _kind, told = self.ask("/api/undo", {"number": history[0]["id"]})

        self.assertEqual(len(history), 1)
        self.assertFalse(history[0]["can_undo"])  # the original went to the bin
        self.assertEqual(status, 400)
        self.assertIn("error", told)

    def test_what_makes_no_sense_is_refused_with_a_reason(self):
        self.assertEqual(self.ask("/api/nothing")[0], 404)
        self.assertEqual(self.ask("/api/enqueue", {"ids": "all"})[0], 400)
        self.assertEqual(self.ask("/api/scan", {"folders": "E:\\"})[0], 400)
        request = urllib.request.Request(self.server.address + "api/scan", data=b"{not json",
                                         headers={"X-Token": TOKEN}, method="POST")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=10)
        self.assertEqual(caught.exception.code, 400)

    def test_asking_to_leave(self):
        self.assertFalse(self.server.quit.is_set())

        self.ask("/api/quit", {})

        self.assertTrue(self.server.quit.is_set())

    def test_it_knows_how_long_nobody_has_been_looking(self):
        seen = self.server.seen

        self.ask("/api/changes")

        self.assertFalse(seen)
        self.assertTrue(self.server.seen)
        self.assertLess(self.server.quiet_for(), 5)


class LookingForFolders(Serving):
    def test_the_folders_inside_a_folder(self):
        (self.library / "Series").mkdir()
        (self.library / "anime").mkdir()
        (self.library / "film.mkv").write_bytes(b"x")

        told = self.ask("/api/browse?path=" + urllib.request.quote(str(self.library)))[2]

        self.assertEqual(told["path"], str(self.library))
        self.assertEqual(told["parent"], str(self.root))
        self.assertEqual([folder["name"] for folder in told["folders"]], ["anime", "Series"])
        self.assertEqual(told["folders"][0]["path"], str(self.library / "anime"))

    def test_the_drives_when_no_folder_is_named(self):
        told = self.ask("/api/browse")[2]

        self.assertIsNone(told["parent"])
        self.assertIn(Path(tempfile.gettempdir()).anchor.upper(),
                      [folder["path"].upper() for folder in told["folders"]])

    def test_above_a_drive_are_the_drives(self):
        drive = Path(tempfile.gettempdir()).anchor

        self.assertEqual(web.browse(drive)["parent"], "")

    def test_a_folder_that_is_not_there(self):
        status, _kind, told = self.ask("/api/browse?path=" + urllib.request.quote(
            str(self.library / "nothing")))

        self.assertEqual(status, 400)
        self.assertIn("error", told)


if __name__ == "__main__":
    import unittest
    unittest.main()
