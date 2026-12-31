"""The ways two spellings of one key can differ, and how to undo each."""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from collections.abc import Iterable
from decimal import Decimal

import pandas as pd

INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u2060\ufeff]")
ISO_DATE = re.compile(r"\d{4}-\d\d-\d\d([T ]\d\d:\d\d(:\d\d(\.\d+)?)?)?")
PUNCTUATION = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u02bc": "'", "\u201c": '"', "\u201d": '"'}
    | dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2212", "-")
)


def _as_text(value):
    """Write numbers and dates the way a text column would hold them."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    if isinstance(value, Decimal):
        return format(value.normalize(), "f") if value.is_finite() else str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, dt.date):
        return _date_text(value)
    if isinstance(value, str) and ISO_DATE.fullmatch(value):
        try:
            return _date_text(dt.datetime.fromisoformat(value))
        except ValueError:
            return value
    return value


def _date_text(value: dt.date) -> str:
    text = value.isoformat()
    return text.removesuffix("T00:00:00")


def _strip_accents(text: str) -> str:
    letters = unicodedata.normalize("NFD", text)
    return "".join(c for c in letters if not unicodedata.combining(c))


# Applied in this order. "type" is the only one that touches values that are not text.
REPAIRS = {
    "type": "number or date against text",
    "invisible": "invisible characters",
    "spaces": "extra or unusual spaces",
    "decimal": "a trailing .0",
    "zeros": "leading zeros",
    "unicode": "same letters, different Unicode form",
    "punctuation": "curly quotes or long dashes",
    "case": "letter case",
    "accents": "accents",
}

_ON_TEXT = {
    "invisible": lambda s: INVISIBLE.sub("", s),
    "spaces": lambda s: " ".join(s.split()),
    "decimal": lambda s: re.sub(r"^([+-]?[0-9]+)\.0+$", r"\1", s),
    "zeros": lambda s: re.sub(r"^0+(?=[0-9]+$)", "", s),
    "unicode": lambda s: unicodedata.normalize("NFC", s),
    "punctuation": lambda s: s.translate(PUNCTUATION),
    "case": str.casefold,
    "accents": _strip_accents,
}


def repair(value, names: Iterable[str]):
    """Apply the named repairs to one key value."""
    wanted = set(names)
    if "type" in wanted:
        value = _as_text(value)
    if isinstance(value, str):
        for name, function in _ON_TEXT.items():
            if name in wanted:
                value = function(value)
    return value


def effective(value) -> set[str]:
    """Names of the repairs that change the value when all of them are applied in order."""
    names = set()
    text = _as_text(value)
    if text is not value:
        names.add("type")
    if isinstance(text, str):
        for name, function in _ON_TEXT.items():
            changed = function(text)
            if changed != text:
                names.add(name)
                text = changed
    return names


def clean(keys: pd.Series, repairs: Iterable[str]) -> pd.Series:
    """Return the key column with the named repairs applied. Missing values stay missing."""
    names = [repairs] if isinstance(repairs, str) else list(repairs)
    unknown = [name for name in names if name not in REPAIRS]
    if unknown:
        raise ValueError(f"unknown repair {unknown[0]!r}; choose from {', '.join(REPAIRS)}")
    values = [None if pd.isna(v) else repair(v, names) for v in keys.tolist()]
    return pd.Series(values, index=keys.index, name=keys.name, dtype=object)
