"""What `explain` found, and how it prints."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

SHOWN = 5


@dataclass(frozen=True)
class Reason:
    text: str
    rows: int
    keys: int
    left_example: tuple
    right_example: tuple


@dataclass(frozen=True)
class RepairResult:
    column: object
    name: str
    rows: int
    clashes: list[list[tuple]]
    left_groups: list[list[tuple]]

    @property
    def safe(self) -> bool:
        return not self.clashes


@dataclass(frozen=True, repr=False)
class Report:
    left_columns: list
    right_columns: list
    rows: int
    matched: int
    matched_on_missing: int
    no_key: int
    absent: dict[tuple, int]
    reasons: list[Reason]
    repairs: list[RepairResult]
    chosen: dict[int, list[str]]
    matched_after: int
    unmatched: pd.DataFrame

    def __repr__(self) -> str:
        parts = [self._summary()]
        if self.reasons:
            parts += [self._reasons(), self._repairs()]
        if self.chosen:
            parts.append(self._code())
        if self.absent:
            parts.append(self._absent())
        return "\n\n".join(parts)

    def _summary(self) -> str:
        written = sum(reason.rows for reason in self.reasons)
        lines = [
            (self.rows, "rows in the left table"),
            (self.matched, "match"),
            (written, "do not match, but the key is there, written differently"),
            (sum(self.absent.values()), "have a key that is not in the right table"),
            (self.no_key, "have no key"),
        ]
        width = len(f"{self.rows:,}")
        text = "\n".join(f"{count:>{width},}  {label}" for count, label in lines)
        if self.matched_on_missing:
            text += (
                f"\n\nWatch out: {self.matched_on_missing:,} of the matches have a missing value in the key. "
                "pandas joins missing to missing."
            )
        return text

    def _reasons(self) -> str:
        table = [("rows", "keys", "left", "right", "difference")]
        for r in self.reasons:
            table.append((f"{r.rows:,}", f"{r.keys:,}", _show(r.left_example), _show(r.right_example), r.text))
        return "Written differently\n" + _align(table, right_aligned=2)

    def _repairs(self) -> str:
        several = len(self.right_columns) > 1
        table = []
        for r in self.repairs:
            verdict = "safe, right keys stay different"
            if r.clashes:
                verdict = f"NOT SAFE, right keys become equal: {_groups(r.clashes)}"
            elif r.left_groups:
                verdict += f"; left keys become equal: {_groups(r.left_groups)}"
            name = f"{r.column}: {r.name}" if several else r.name
            table.append((name, f"{_rows(r.rows)} need{'s' if r.rows == 1 else ''} it", verdict))
        return "Repairs\n" + _align(table)

    def _code(self) -> str:
        lines = []
        for i, names in self.chosen.items():
            for side, column in (("left", self.left_columns[i]), ("right", self.right_columns[i])):
                lines.append(f"  {side}[{column!r}] = mismerge.clean({side}[{column!r}], {names!r})")
        lines.append(f"  After this {self.matched_after:,} of {self.rows:,} rows match.")
        return "Apply the safe ones\n" + "\n".join(lines)

    def _absent(self) -> str:
        shown = [f"  {_show(key)}  ({_rows(n)})" for key, n in list(self.absent.items())[:SHOWN]]
        if len(self.absent) > SHOWN:
            shown.append(f"  and {len(self.absent) - SHOWN:,} more keys, see report.unmatched")
        return "Not in the right table\n" + "\n".join(shown)


def _rows(count: int) -> str:
    return "1 row" if count == 1 else f"{count:,} rows"


def _groups(groups: list[list[tuple]]) -> str:
    pair = " and ".join(_show(key) for key in groups[0][:2])
    return pair if len(groups) == 1 else f"{pair}, {len(groups) - 1:,} more"


def _show(key: tuple) -> str:
    """Show a key so that invisible characters can be seen."""
    texts = [ascii(v) if isinstance(v, str) and not v.isprintable() else repr(v) for v in key]
    texts = [t if len(t) <= 40 else t[:37] + "..." for t in texts]
    return texts[0] if len(texts) == 1 else "(" + ", ".join(texts) + ")"


def _align(table: list[tuple], right_aligned: int = 0) -> str:
    widths = [max(len(row[i]) for row in table) for i in range(len(table[0]))]
    lines = []
    for row in table:
        cells = [c.rjust(w) if i < right_aligned else c.ljust(w) for i, (c, w) in enumerate(zip(row, widths))]
        lines.append("  " + "  ".join(cells).rstrip())
    return "\n".join(lines)
