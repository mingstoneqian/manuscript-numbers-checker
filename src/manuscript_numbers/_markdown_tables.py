"""Check explicitly labelled totals in simple Markdown pipe tables."""
from __future__ import annotations

import re
from decimal import Decimal, localcontext
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .core import Report

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_DIVIDER = re.compile(r":?-{3,}:?")
_NUMBER = re.compile(r"[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?")
_TOTAL_LABELS = {"sum", "total"}


def _outside_code(text):
    """Keep source line numbers while hiding fenced and indented code blocks."""
    fence = None
    for line in text.splitlines():
        marker = _FENCE.match(line)
        if fence is not None:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            yield ""
        elif marker:
            fence = marker[1]
            yield ""
        elif line.startswith(("    ", "\t")):
            yield ""
        else:
            yield line


def _cells(line):
    if "|" not in line or r"\|" in line:
        return []
    return [cell.strip() for cell in line.strip().removeprefix("|").removesuffix("|").split("|")]


def _tables(text):
    lines = list(_outside_code(text))
    i = 0
    while i + 1 < len(lines):
        headers = _cells(lines[i])
        dividers = _cells(lines[i + 1])
        if (len(headers) < 2 or len(headers) != len(dividers)
                or not all(_DIVIDER.fullmatch(cell) for cell in dividers)):
            i += 1
            continue
        rows = []
        valid = True
        i += 2
        while i < len(lines) and "|" in lines[i]:
            cells = _cells(lines[i])
            if len(cells) != len(headers):
                valid = False
            else:
                rows.append((i + 1, cells))
            i += 1
        if valid and rows:
            yield headers, rows


def _check_sum(report, label, total, parts, line):
    if not parts or not _NUMBER.fullmatch(total) or not all(_NUMBER.fullmatch(p) for p in parts):
        return
    values = [Decimal(part.replace(",", "")) for part in parts]
    stated = Decimal(total.replace(",", ""))
    # Allow for both differing decimal scales and carry from adding many rows.
    with localcontext() as ctx:
        highest_place = max(value.adjusted() for value in values)
        lowest_place = min(value.as_tuple().exponent for value in values)
        ctx.prec = highest_place - lowest_place + len(str(len(values))) + 1
        calculated = sum(values)
    report.add("table-total", calculated == stated, label,
               f"sum {calculated:f}, stated {stated:f}", f"line {line}")


def check_markdown_tables(text: str, report: Report) -> None:
    for headers, rows in _tables(text):
        has_total_row = rows[-1][1][0].casefold() in _TOTAL_LABELS
        data_rows = rows[:-1] if has_total_row else rows
        if len(headers) > 2 and headers[-1].casefold() in _TOTAL_LABELS:
            for line, cells in data_rows:
                _check_sum(report, f"row {cells[0]}", cells[-1], cells[1:-1], line)
        if has_total_row:
            line, totals = rows[-1]
            for col in range(1, len(headers)):
                _check_sum(report, f"column {headers[col]}", totals[col],
                           [cells[col] for _, cells in data_rows], line)
