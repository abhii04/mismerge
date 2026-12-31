import datetime as dt
from decimal import Decimal

import pandas as pd
import pytest

from mismerge import clean
from mismerge.repairs import repair


@pytest.mark.parametrize(
    "name, value, expected",
    [
        ("type", 1001, "1001"),
        ("type", 1001.0, "1001"),
        ("type", 7.5, "7.5"),
        ("type", Decimal("100"), "100"),
        ("type", True, True),
        ("type", float("inf"), "inf"),
        ("type", dt.date(2026, 3, 1), "2026-03-01"),
        ("type", pd.Timestamp("2026-03-01"), "2026-03-01"),
        ("type", "2026-03-01 00:00:00", "2026-03-01"),
        ("type", "2026-03-01 09:30", "2026-03-01T09:30:00"),
        ("type", "2026-13-45", "2026-13-45"),
        ("invisible", "\ufeffA1\u200b", "A1"),
        ("spaces", "\u00a0New  York ", "New York"),
        ("decimal", "1001.0", "1001"),
        ("decimal", "1.0.0", "1.0.0"),
        ("decimal", "10.05", "10.05"),
        ("zeros", "00420", "420"),
        ("zeros", "000", "0"),
        ("zeros", "0A1", "0A1"),
        ("unicode", "Co\u0302te", "C\u00f4te"),
        ("punctuation", "O\u2019Brien \u2013 Smith", "O'Brien - Smith"),
        ("case", "DE", "de"),
        ("accents", "C\u00f4te", "Cote"),
    ],
)
def test_each_repair(name, value, expected):
    result = repair(value, [name])
    assert result == expected and type(result) is type(expected)


def test_repairs_run_in_their_own_order_whatever_order_is_asked():
    assert repair(" 007.0 ", ["zeros", "decimal", "spaces"]) == "7"


def test_clean_keeps_index_name_and_missing_values():
    column = pd.Series([" a", None, float("nan"), "b "], index=[3, 3, 1, 0], name="k")
    result = clean(column, ["spaces"])
    assert result.name == "k"
    assert result.index.tolist() == [3, 3, 1, 0]
    assert result.isna().tolist() == [False, True, True, False]
    assert result.iloc[0] == "a" and result.iloc[3] == "b"


def test_clean_rejects_unknown_repair():
    with pytest.raises(ValueError, match="unknown repair 'trim'"):
        clean(pd.Series(["a"]), "trim")
