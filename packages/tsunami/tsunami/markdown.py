"""Markdown tables for the run reports."""

from collections.abc import Iterable, Sequence


def table(
    header: Sequence[str], rows: Iterable[Sequence[str]], text_columns: int = 0
) -> list[str]:
    """Return a table's lines. The first `text_columns` columns align left and
    the rest, which hold numbers, align right."""
    rules = ["---"] * text_columns + ["---:"] * (len(header) - text_columns)
    return [_row(header), _row(rules), *(_row(cells) for cells in rows)]


def _row(cells: Sequence[str]) -> str:
    return "| " + " | ".join(cells) + " |"
