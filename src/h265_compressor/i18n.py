"""What the program says, in the language the person chose.

The program is written in English. For Spanish, each English sentence is
looked up in a catalog (`i18n_es`); one missing there is said in English.
Sentences carry their values as {names}, filled in after the lookup, so the
catalog holds whole sentences and each language puts the values where its
grammar wants them. Codes, paths and what tools say are never translated.
"""
from __future__ import annotations

from h265_compressor.i18n_es import CATALOG as _SPANISH

LANGUAGES = ("en", "es")
_CATALOGS = {"es": _SPANISH}
_current = "en"


def set_language(code: str) -> None:
    """Say everything from now on in this language ("en" or "es"; anything else is English)."""
    global _current
    _current = code if code in LANGUAGES else "en"


def language() -> str:
    return _current


def tr(text: str, **values) -> str:
    """`text`, an English sentence, in the current language, with its {values} filled in."""
    said = _CATALOGS.get(_current, {}).get(text, text)
    return said.format(**values) if values else said


def plural(count: int, one: str, many: str, **values) -> str:
    """`one` when there is a single thing and `many` otherwise; {count} is the number."""
    return tr(one if count == 1 else many, count=count, **values)
