import random

import pandas as pd
import pytest

import mismerge


def tables(left, right):
    return pd.DataFrame({"k": left}), pd.DataFrame({"k": right})


def reasons(report):
    return {reason.text: reason.rows for reason in report.reasons}


def test_counts_rows_and_names_the_reason():
    left, right = tables(["A1", "a2 ", "a2 ", "zz", None, "  "], ["A1", "A2", "B9"])
    report = mismerge.explain(left, right, on="k")
    assert (report.rows, report.matched, report.no_key) == (6, 1, 2)
    assert reasons(report) == {"extra or unusual spaces + letter case": 2}
    assert report.absent == {("zz",): 1}
    assert report.matched_after == 3


def test_only_the_repairs_that_are_needed_are_named():
    left, right = tables(["\u00c5land"], ["Aland"])
    assert reasons(mismerge.explain(left, right, on="k")) == {"accents": 1}


def test_numbers_against_text():
    left, right = tables([1001, 1003], ["01001", "1003"])
    report = mismerge.explain(left, right, on="k")
    assert reasons(report) == {
        "number or date against text": 1,
        "number or date against text + leading zeros": 1,
    }
    assert report.matched_after == 2


def test_mixed_column_from_a_bad_read():
    left, right = tables([1, "2", 3], ["1", "2", "3"])
    report = mismerge.explain(left, right, on="k")
    assert report.matched == 1
    assert reasons(report) == {"number or date against text": 2}


def test_repair_that_joins_different_right_keys_is_not_applied():
    left, right = tables(["ab ", "AC"], ["ab", "aB", "ac"])
    report = mismerge.explain(left, right, on="k")
    verdicts = {r.name: r.safe for r in report.repairs}
    assert verdicts == {"spaces": True, "case": False}
    assert report.chosen == {0: ["spaces"]}
    assert report.matched_after == 1
    assert "NOT SAFE" in repr(report)


def test_left_keys_that_become_equal_are_mentioned():
    left, right = tables(["de", "De"], ["DE"])
    report = mismerge.explain(left, right, on="k")
    assert report.repairs[0].safe
    assert "left keys become equal: 'De' and 'de'" in repr(report)


def test_several_key_columns():
    left = pd.DataFrame({"state": ["TX", "TX"], "no": [1, 9]})
    right = pd.DataFrame({"st": ["tx"], "num": ["001"]})
    report = mismerge.explain(left, right, left_on=["state", "no"], right_on=["st", "num"])
    assert reasons(report) == {"state: letter case + no: number or date against text + no: leading zeros": 1}
    assert report.absent == {("TX", 9): 1}
    assert report.chosen == {0: ["case"], 1: ["type", "zeros"]}


def test_missing_keys_that_pandas_joins_are_pointed_out():
    left, right = tables(["a", None], ["a", float("nan")])
    report = mismerge.explain(left, right, on="k")
    assert report.matched == len(left.merge(right, on="k")) == 2
    assert "missing to missing" in repr(report)


def test_unmatched_keeps_the_index_of_the_left_table():
    left = pd.DataFrame({"k": ["x", "Y", "q"]}, index=[10, 11, 12])
    right = pd.DataFrame({"k": ["x", "y"]})
    rows = mismerge.explain(left, right, on="k").unmatched
    assert rows.index.tolist() == [11, 12]
    assert rows["partner"].tolist()[0] == "y"
    assert rows["reason"].tolist() == ["letter case", "not in the other table"]


def test_inputs_are_not_changed():
    left, right = tables(["a "], ["a"])
    before = left.copy(), right.copy()
    mismerge.explain(left, right, on="k")
    pd.testing.assert_frame_equal(left, before[0])
    pd.testing.assert_frame_equal(right, before[1])


@pytest.mark.parametrize("left, right", [([], ["a"]), (["a"], []), ([], [])])
def test_empty_tables(left, right):
    report = mismerge.explain(*tables(left, right), on="k")
    assert report.matched == 0 and report.rows == len(left)
    assert repr(report)


def test_argument_errors():
    left, right = tables(["a"], ["a"])
    with pytest.raises(KeyError, match="no column 'x' in the left table"):
        mismerge.explain(left, right, on="x")
    with pytest.raises(ValueError):
        mismerge.explain(left, right)
    with pytest.raises(ValueError):
        mismerge.explain(left, right, on="k", left_on="k")


def apply_chosen(report, left, right):
    left, right = left.copy(), right.copy()
    for i, names in report.chosen.items():
        for table, column in ((left, report.left_columns[i]), (right, report.right_columns[i])):
            table[column] = mismerge.clean(table[column], names)
    return left, right


def pandas_matches(left, right, on):
    merged = left.merge(right.drop_duplicates(on), on=on, how="left", indicator=True)
    assert len(merged) == len(left)
    return int((merged["_merge"] == "both").sum())


def test_counts_agree_with_pandas_before_and_after():
    pieces = ["a", "A", "\u00e9", "e\u0301", "0", "7", ".0", " ", "\u00a0", "\u200b", "-", "\u2013", 7, 7.0, 0, None]
    rng = random.Random(4)

    def key():
        if rng.random() < 0.3:
            return rng.choice(pieces)
        return "".join(str(rng.choice(pieces[:12])) for _ in range(rng.randint(1, 3)))

    for _ in range(150):
        left = pd.DataFrame({"k": pd.Series([key() for _ in range(12)], dtype=object), "g": rng.choices("xX", k=12)})
        right = pd.DataFrame({"k": pd.Series([key() for _ in range(12)], dtype=object), "g": rng.choices("xX", k=12)})
        for on in ("k", ["k", "g"]):
            report = mismerge.explain(left, right, on=on)
            assert report.matched == pandas_matches(left, right, on)
            clean_left, clean_right = apply_chosen(report, left, right)
            assert report.matched_after == pandas_matches(clean_left, clean_right, on)
            assert len(clean_right.drop_duplicates(on)) == len(right.drop_duplicates(on))
            assert report.matched_after >= report.matched
