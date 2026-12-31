"""Compare the keys of two tables and work out why some do not match."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable

import pandas as pd

from .repairs import REPAIRS, effective, repair
from .report import Reason, RepairResult, Report

# A repair applied to one key column: (column position, repair name).
Step = tuple[int, str]


def explain(left: pd.DataFrame, right: pd.DataFrame, on=None, *, left_on=None, right_on=None) -> Report:
    """Explain why rows of `left` find no partner in `right`.

    Takes the same key arguments as `pandas.merge`. Neither table is changed.
    """
    left_columns, right_columns = _key_columns(left, right, on, left_on, right_on)
    left_rows = _keys(left, left_columns)
    left_counts = Counter(left_rows)
    right_keys = set(_keys(right, right_columns))

    unmatched = [key for key in left_counts if key not in right_keys]
    empty = {key for key in unmatched if _has_blank(key)}
    partners = _find_partners([key for key in unmatched if key not in empty], right_keys, len(left_columns))
    absent = [key for key in unmatched if key not in empty and key not in partners]

    results, chosen = _judge_repairs(partners, left_counts, right_keys, right_columns)
    repaired_right = {_apply(key, chosen) for key in right_keys}
    after = sum(n for key, n in left_counts.items() if _apply(key, chosen) in repaired_right)

    return Report(
        left_columns=left_columns,
        right_columns=right_columns,
        rows=len(left_rows),
        matched=sum(n for key, n in left_counts.items() if key in right_keys),
        matched_on_missing=sum(n for key, n in left_counts.items() if key in right_keys and None in key),
        no_key=sum(left_counts[key] for key in empty),
        absent={key: left_counts[key] for key in sorted(absent, key=lambda k: -left_counts[k])},
        reasons=_group_reasons(partners, left_counts, left_columns),
        repairs=results,
        chosen={
            i: [name for name in REPAIRS if (i, name) in chosen]
            for i in range(len(left_columns))
            if any(step[0] == i for step in chosen)
        },
        matched_after=after,
        unmatched=_unmatched_rows(left, left_rows, right_keys, partners, empty, left_columns),
    )


def _key_columns(left, right, on, left_on, right_on):
    if on is not None and (left_on is not None or right_on is not None):
        raise ValueError("pass either on, or left_on and right_on")
    left_columns = _as_list(on if on is not None else left_on)
    right_columns = _as_list(on if on is not None else right_on)
    if not left_columns or len(left_columns) != len(right_columns):
        raise ValueError("name the key columns with on, or with left_on and right_on of equal length")
    for side, frame, columns in (("left", left, left_columns), ("right", right, right_columns)):
        for column in columns:
            if column not in frame.columns:
                raise KeyError(f"no column {column!r} in the {side} table")
    return left_columns, right_columns


def _as_list(columns) -> list:
    if columns is None:
        return []
    return list(columns) if isinstance(columns, list) else [columns]


def _keys(frame: pd.DataFrame, columns: list) -> list[tuple]:
    """Key of every row as a tuple, with every kind of missing value written as None."""
    values = []
    for column in columns:
        missing = frame[column].isna().tolist()
        values.append([None if gone else v for v, gone in zip(frame[column].tolist(), missing)])
    return list(zip(*values))


def _has_blank(key: tuple) -> bool:
    return any(v is None or (isinstance(v, str) and not repair(v, ("invisible", "spaces"))) for v in key)


def _apply(key: tuple, steps) -> tuple:
    return tuple(
        repair(value, [name for column, name in steps if column == i]) for i, value in enumerate(key)
    )


def _find_partners(keys: list[tuple], right_keys: set[tuple], width: int) -> dict[tuple, list]:
    """Map each key to its right-hand partners, as (partner, repairs needed) with fewest repairs first."""
    every_step = [(i, name) for i in range(width) for name in REPAIRS]
    by_fully_repaired = defaultdict(list)
    for key in right_keys:
        if not _has_blank(key):
            by_fully_repaired[_apply(key, every_step)].append(key)

    partners = {}
    for key in keys:
        candidates = by_fully_repaired.get(_apply(key, every_step), [])
        if candidates:
            found = [(partner, _needed(key, partner)) for partner in candidates]
            partners[key] = sorted(found, key=lambda pair: (len(pair[1]), repr(pair[0])))
    return partners


def _needed(key: tuple, partner: tuple) -> tuple[Step, ...]:
    """Drop every repair the pair can do without, trying the riskiest first."""
    needed = [
        (i, name)
        for i, (value, other) in enumerate(zip(key, partner))
        for active in [effective(value) | effective(other)]
        for name in REPAIRS
        if name in active
    ]
    for step in reversed(needed):
        fewer = [s for s in needed if s != step]
        if _apply(key, fewer) == _apply(partner, fewer):
            needed = fewer
    return tuple(needed)


def _judge_repairs(partners, left_counts, right_keys, right_columns):
    """Add repairs one at a time, and leave out any that makes two right-hand keys equal."""
    rescues = Counter()
    for key, found in partners.items():
        for step in found[0][1]:
            rescues[step] += left_counts[key]

    order = {name: i for i, name in enumerate(REPAIRS)}
    chosen: list[Step] = []
    results = []
    for step in sorted(rescues, key=lambda s: (s[0], order[s[1]])):
        clashes = _clashes(right_keys, [*chosen, step])
        left_groups = _clashes(left_counts, [*chosen, step])
        results.append(RepairResult(right_columns[step[0]], step[1], rescues[step], clashes, left_groups))
        if not clashes:
            chosen.append(step)
    return results, chosen


def _clashes(keys: Iterable[tuple], steps: list[Step]) -> list[list[tuple]]:
    """Groups of different keys that the repairs would make equal."""
    groups = defaultdict(list)
    for key in keys:
        groups[_apply(key, steps)].append(key)
    return sorted((sorted(g, key=repr) for g in groups.values() if len(g) > 1), key=repr)


def _group_reasons(partners, left_counts, left_columns) -> list[Reason]:
    grouped = defaultdict(list)
    for key, found in partners.items():
        grouped[found[0][1]].append(key)
    reasons = []
    for steps, keys in grouped.items():
        example = max(keys, key=lambda k: left_counts[k])
        reasons.append(
            Reason(
                text=_describe(steps, left_columns),
                rows=sum(left_counts[k] for k in keys),
                keys=len(keys),
                left_example=example,
                right_example=partners[example][0][0],
            )
        )
    return sorted(reasons, key=lambda r: -r.rows)


def _describe(steps, left_columns) -> str:
    if len(left_columns) == 1:
        return " + ".join(REPAIRS[name] for _, name in steps)
    return " + ".join(f"{left_columns[i]}: {REPAIRS[name]}" for i, name in steps)


def _unmatched_rows(left, left_rows, right_keys, partners, empty, left_columns) -> pd.DataFrame:
    """One line per unmatched left row, on the index of the left table."""
    positions = [i for i, key in enumerate(left_rows) if key not in right_keys]
    lines = []
    for i in positions:
        key = left_rows[i]
        if key in empty:
            lines.append(("no key", None, 0))
        elif key in partners:
            found = partners[key]
            lines.append((_describe(found[0][1], left_columns), _plain(found[0][0]), len(found)))
        else:
            lines.append(("not in the other table", None, 0))
    rows = left.iloc[positions][list(dict.fromkeys(left_columns))].copy()
    details = pd.DataFrame(lines, columns=["reason", "partner", "candidates"], index=rows.index)
    return pd.concat([rows, details], axis=1)


def _plain(key: tuple):
    return key[0] if len(key) == 1 else key
