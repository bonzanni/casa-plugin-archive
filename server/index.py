"""Index rows and the index check.

``index_row`` renders one record card as one INDEX.md row, the same way
every time. ``check_index`` reports the mechanical limits of an INDEX.md
text; everything it finds is a problem except a stale record count, which is
a warning. Neither rewrites anything or judges meaning: a row says what the
card says.
"""

from __future__ import annotations

import re

import vocab
from cards import CardError, Finding, base_name, check_card, parse_card, unescape

HEADER_ROW = "| ID | Date | Title | Type | Status | Parties | File |"
SEPARATOR_ROW = "|---|---|---|---|---|---|---|"

_COLUMNS = 7
_GENERATED = re.compile(
    r"Generated from _records/ · as of [0-9]{4}-[0-9]{2}-[0-9]{2} · ([0-9]+) records · baseline v1"
)
_SEPARATOR_CELL = re.compile(r":?-+:?")
_SEE_ALSO = "→ "


def _cell(value) -> str:
    """Text of one cell: ``|`` becomes ``/``, whitespace runs become one space."""
    text = value if isinstance(value, str) else ""
    return " ".join(text.replace("|", "/").split())


def index_row(card_text: str) -> str:
    """The INDEX.md row of a card; raises CardError when the card has problems."""
    problems = [f.code for f in check_card(card_text) if f.level == "problem"]
    if problems:
        raise CardError("card_has_problems",
                        "the card has problems, so it has no index row: " + ", ".join(problems))
    header = parse_card(card_text).header

    title = _cell(header.get("title"))
    title_en = _cell(header.get("title_en"))
    if title_en:
        title = f"{title} ({title_en})"

    parties = header.get("parties")
    parties = parties if isinstance(parties, list) else []

    if header.get("status") == "missing":
        file_cell = f"missing: {_cell(header.get('original_held_by'))}"
    else:
        original = next(f for f in header["files"]
                        if isinstance(f, dict) and f.get("role") == "original")
        file_cell = _cell(base_name(original["path"]))

    cells = [
        _cell(header.get("id")),
        _cell(header.get("date")),
        title,
        _cell(header.get("type")),
        _cell(header.get("status")),
        "; ".join(_cell(p) for p in parties),
        file_cell,
    ]
    return "| " + " | ".join(cells) + " |"


def _cells(line: str) -> list[str] | None:
    """Cells of a table row, or None when the row is not closed by a pipe."""
    stripped = line.strip()
    if len(stripped) < 2 or not stripped.endswith("|"):
        return None
    return [c.strip() for c in stripped[1:-1].split("|")]


def _is_separator(line: str) -> bool:
    cells = _cells(line)
    return bool(cells) and all(_SEPARATOR_CELL.fullmatch(c) for c in cells)


def check_index(text: str) -> list[Finding]:
    """Mechanical problems and warnings of an INDEX.md text, in a stable order."""
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode("utf-8", errors="replace")
    size = len(text.encode("utf-8", errors="replace"))  # as stored: the limit is about what Drive returns
    text = unescape(text)
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    def problem(code: str, message: str) -> Finding:
        return Finding("problem", code, message)

    out: list[Finding] = []
    first = next((l for l in lines if l.strip()), "")
    if not first.startswith("# "):
        out.append(problem("no_title", "the first line must be a title: \"# {folder name}\""))

    stated = None
    for line in lines:
        m = _GENERATED.fullmatch(line.strip())
        if m:
            stated = int(m.group(1))
            break
    if stated is None:
        out.append(problem("no_generated_line",
                           "missing the line \"Generated from _records/ · as of YYYY-MM-DD · N records · baseline v1\""))

    headers = [n for n, l in enumerate(lines) if l.strip() == HEADER_ROW]
    if not headers:
        out.append(problem("no_header_row", f"missing the table header row: {HEADER_ROW}"))
    for n in headers:
        # Without its separator line of seven cells Markdown shows no table at all.
        under = lines[n + 1] if n + 1 < len(lines) else ""
        if not (_is_separator(under) and len(_cells(under)) == _COLUMNS):
            out.append(problem("no_header_row", f"line {n + 1}: directly under the header row there must be "
                                                f"the separator line {SEPARATOR_ROW}"))

    records = 0
    see_also = 0
    ids: dict[str, int] = {}
    broken: list[Finding] = []
    for number, line in enumerate(lines, start=1):
        if line.startswith(_SEE_ALSO):
            see_also += 1
            continue
        if not line.lstrip().startswith("|"):
            continue
        if line.strip() == HEADER_ROW or _is_separator(line):
            continue
        records += 1
        cells = _cells(line)
        if cells is None or len(cells) != _COLUMNS:
            broken.append(problem(f"broken_row:{number}",
                                  f"line {number}: a row needs exactly {_COLUMNS} cells"))
            continue
        ids[cells[0]] = ids.get(cells[0], 0) + 1
    out.extend(broken)

    out.extend(problem(f"duplicate_id:{id_}", f"the id {id_} appears in {n} rows")
               for id_, n in ids.items() if n > 1)

    if stated is not None and stated != records:
        # A filing adds one row in one edit; the generated line is brought up
        # to date when the rows are rebuilt, so a stale count is no problem.
        out.append(Finding("warning", "count_mismatch",
                           f"the generated line says {stated} records but the table has {records}; "
                           "the count is refreshed at tidy-up"))
    if records + see_also > vocab.INDEX_MAX_ROWS:
        out.append(problem("too_many_rows",
                           f"{records + see_also} rows; at most {vocab.INDEX_MAX_ROWS}: split the section"))
    if size > vocab.INDEX_MAX_BYTES:
        out.append(problem("too_big", f"{size} bytes; at most {vocab.INDEX_MAX_BYTES}"))
    return out
