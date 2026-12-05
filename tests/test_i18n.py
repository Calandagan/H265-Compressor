"""The program in English and in Spanish: every sentence it can say has its Spanish."""
import ast
import json
import re
import string
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

import h265_compressor
from h265_compressor.core import engine
from h265_compressor.core.analysis import Analysis
from h265_compressor.i18n import language, plural, set_language, tr
from h265_compressor.i18n_es import CATALOG
from h265_compressor.web import server as web

SOURCE = Path(h265_compressor.__file__).resolve().parent
STATIC = web.STATIC


class Saying(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_english_unless_spanish_is_asked(self):
        self.assertEqual(language(), "en")
        self.assertEqual(tr("Already HEVC"), "Already HEVC")

        set_language("es")

        self.assertEqual(language(), "es")
        self.assertEqual(tr("Already HEVC"), "Ya es HEVC")

    def test_a_language_it_does_not_know_is_english(self):
        set_language("fr")

        self.assertEqual(language(), "en")
        self.assertEqual(tr("Already HEVC"), "Already HEVC")

    def test_the_values_go_in_after_the_sentence_is_found(self):
        set_language("es")

        self.assertEqual(tr("A file named {name} already exists", name="{a}.mkv"),
                         "Ya existe un archivo llamado {a}.mkv")
        self.assertEqual(tr("Expected saving {saving:.0%}", saving=0.25), "Ahorro previsto 25%")

    def test_one_thing_and_several(self):
        one, many = "{count} data track is not kept", "{count} data tracks are not kept"

        self.assertEqual(plural(1, one, many), "1 data track is not kept")
        self.assertEqual(plural(0, one, many), "0 data tracks are not kept")
        set_language("es")
        self.assertEqual(plural(1, one, many), "No se conserva 1 pista de datos")
        self.assertEqual(plural(3, one, many), "No se conservan 3 pistas de datos")

    def test_a_sentence_missing_from_the_catalog_is_said_in_english(self):
        set_language("es")

        self.assertEqual(tr("Nobody wrote this one"), "Nobody wrote this one")

    def test_why_a_measure_left_a_film_alone_is_said_in_the_language_of_the_day(self):
        # What was measured keeps a code, not a sentence: old measures follow the language.
        found = Analysis(None, why="unreachable")

        self.assertEqual(engine.why_not(found), "It cannot be made smaller without it showing")
        set_language("es")
        self.assertEqual(engine.why_not(found), "No se puede reducir sin que se note")


def _names(text: str) -> set[str]:
    """The {names} of a Python sentence, without their formats."""
    return {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}


def _said_in_python() -> tuple[dict, list]:
    """Every sentence the program gives to `tr` or `plural`, with where it is; and
    the calls whose sentence is not written out, which no test could check."""
    said, hidden = {}, []
    for path in sorted(SOURCE.rglob("*.py")):
        if path.name == "i18n.py":  # the machinery itself, not something said
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), str(path))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
                continue
            if node.func.id == "tr":
                texts = node.args[:1]
            elif node.func.id == "plural":
                texts = node.args[1:3]
            else:
                continue
            where = f"{path.relative_to(SOURCE)}:{node.lineno}"
            if not texts or not all(isinstance(one, ast.Constant) and isinstance(one.value, str)
                                    for one in texts):
                hidden.append(where)
                continue
            for one in texts:
                said.setdefault(one.value, where)
    return said, hidden


class TheSpanishOfTheProgram(unittest.TestCase):
    def test_every_sentence_is_written_where_it_is_said(self):
        said, hidden = _said_in_python()

        self.assertEqual(hidden, [])
        self.assertGreater(len(said), 50)

    def test_every_sentence_has_its_spanish(self):
        said, _hidden = _said_in_python()

        missing = {text: where for text, where in said.items() if text not in CATALOG}
        self.assertEqual(missing, {})

    def test_nothing_in_the_catalog_goes_unsaid(self):
        said, _hidden = _said_in_python()

        self.assertEqual(sorted(set(CATALOG) - set(said)), [])

    def test_both_languages_carry_the_same_values(self):
        for english, spanish in CATALOG.items():
            with self.subTest(english):
                self.assertEqual(_names(english), _names(spanish))
                self.assertTrue(spanish.strip())

    def test_the_spanish_keeps_its_own_quotes(self):
        for english, spanish in CATALOG.items():
            with self.subTest(english):
                self.assertNotIn("“", spanish)
                self.assertNotIn("«", english)


def _spanish_of_the_page() -> list[tuple[str, str]]:
    """The dictionary of i18n.js, as (English, Spanish) pairs in the order written."""
    text = (STATIC / "i18n.js").read_text(encoding="utf-8")
    start = text.index("const SPANISH = ") + len("const SPANISH = ")
    end = text.index("\n};", start) + len("\n}")
    return json.loads(text[start:end], object_pairs_hook=list)


_JS_TEXT = r"'((?:[^'\\\n]|\\.)*)'"


def _unescaped(text: str) -> str:
    return re.sub(r"\\(.)", r"\1", text)


def _said_in_app_js() -> tuple[set, int]:
    """The texts app.js gives to `t` and `plural`, and how many calls do not write theirs out."""
    code = (STATIC / "app.js").read_text(encoding="utf-8")
    said = set()
    calls = re.findall(r"(?<![\w.$])t\(", code)
    written = re.findall(r"(?<![\w.$])t\(\s*" + _JS_TEXT, code)
    said |= {_unescaped(one) for one in written}
    plurals = re.findall(r"(?<![\w.$])plural\(", code)
    both = re.findall(r"(?<![\w.$])plural\([^,()]+,\s*" + _JS_TEXT + r",\s*" + _JS_TEXT, code)
    said |= {_unescaped(one) for pair in both for one in pair}
    return said, len(calls) - len(written) + len(plurals) - len(both)


class _Marked(HTMLParser):
    """The words of index.html that are translated: the text of every element
    marked data-i18n and the attributes named in data-i18n-attr."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.texts, self.attributes, self.wrong = [], [], []
        self._open = None  # (tag, the pieces of its text) while inside a marked element

    def handle_starttag(self, tag, attrs):
        told = dict(attrs)
        if self._open is not None:
            self.wrong.append(f"<{tag}> inside a marked <{self._open[0]}>")
        for name in (told.get("data-i18n-attr") or "").split(","):
            if name.strip():
                if told.get(name.strip()):
                    self.attributes.append(told[name.strip()])
                else:
                    self.wrong.append(f"<{tag}> has no {name.strip()}")
        if "data-i18n" in told:
            self._open = (tag, [])

    def handle_data(self, data):
        if self._open is not None:
            self._open[1].append(data)

    def handle_endtag(self, tag):
        if self._open is not None and tag == self._open[0]:
            self.texts.append(" ".join("".join(self._open[1]).split()))
            self._open = None


def _said_in_the_page() -> _Marked:
    marked = _Marked()
    marked.feed((STATIC / "index.html").read_text(encoding="utf-8"))
    return marked


class TheSpanishOfThePage(unittest.TestCase):
    def test_the_dictionary_is_plain_json_with_each_text_once(self):
        pairs = _spanish_of_the_page()

        self.assertGreater(len(pairs), 100)
        self.assertEqual([text for text, times in Counter(english for english, _ in pairs).items()
                          if times > 1], [])

    def test_every_text_of_app_js_is_written_where_it_is_said(self):
        said, hidden = _said_in_app_js()

        self.assertEqual(hidden, 0)
        self.assertGreater(len(said), 100)

    def test_the_page_marks_what_it_translates(self):
        marked = _said_in_the_page()

        self.assertEqual(marked.wrong, [])
        self.assertIn("Library", marked.texts)
        self.assertIn("Search by name or folder", marked.attributes)

    def test_every_text_has_its_spanish(self):
        spanish = dict(_spanish_of_the_page())
        marked = _said_in_the_page()
        said = _said_in_app_js()[0] | set(marked.texts) | set(marked.attributes)

        self.assertEqual(sorted(said - set(spanish)), [])

    def test_nothing_in_the_dictionary_goes_unsaid(self):
        spanish = dict(_spanish_of_the_page())
        marked = _said_in_the_page()
        said = _said_in_app_js()[0] | set(marked.texts) | set(marked.attributes)

        self.assertEqual(sorted(set(spanish) - said), [])

    def test_both_languages_carry_the_same_values(self):
        for english, spanish in _spanish_of_the_page():
            with self.subTest(english):
                self.assertEqual(set(re.findall(r"\{(\w+)\}", english)),
                                 set(re.findall(r"\{(\w+)\}", spanish)))
                self.assertTrue(spanish.strip())

    def test_the_words_are_there_before_the_page_needs_them(self):
        page = (STATIC / "index.html").read_text(encoding="utf-8")

        self.assertIn('<html lang="{{lang}}">', page)
        self.assertLess(page.index("/static/i18n.js"), page.index("/static/app.js"))


if __name__ == "__main__":
    unittest.main()
