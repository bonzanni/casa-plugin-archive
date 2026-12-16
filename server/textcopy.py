"""Text copies: a document's full text in Markdown, one marker line per page.

A text copy opens with a fenced ``yaml`` header, then for each page a marker
line (``[p.7 | printed iv | scan]``), a blank line, the page body, a blank
line. Markdown only: no PDF code and no file I/O here.

Two escaping rules keep the marker lines trustworthy:

* A BODY line that would itself read as a marker is written with one more
  leading backslash than it had (``[p.3]`` becomes ``\\[p.3]``, ``\\[p.3]``
  becomes ``\\\\[p.3]``); ``parse`` removes exactly one. Round trips are exact.
* A REAL marker as Google Docs saves it, every bracket and pipe escaped
  (``\\[p.3 \\| scan\\]``), is read as a marker. Rule one never escapes the
  closing bracket, so the two forms cannot be confused.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace

import yaml

HEADER_KEYS = ("id", "source", "source_sha256", "total_pages", "text_status", "converter", "made")
STATES = ("text", "scan", "unreadable")

_PRINTED = r"[^|\\\]\n]+"
_PLAIN = rf"\[p\.([0-9]+)(?: \| printed ({_PRINTED}))?(?: \| (scan|unreadable))?\]"
_DOCS = rf"\\\[p\.([0-9]+)(?: \\\| printed ({_PRINTED}))?(?: \\\| (scan|unreadable))?\\\]"
_PLAIN_RE = re.compile(_PLAIN)
_DOCS_RE = re.compile(_DOCS)
# Marker-shaped after any number of leading backslashes (the escaped body lines).
_SHAPED_RE = re.compile(rf"(\\*)(?:{_PLAIN}|{_DOCS})")


class TextCopyError(Exception):
    """A text copy that cannot be read or changed; ``code`` says why."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


@dataclass
class Page:
    number: int
    state: str  # "text" | "scan" | "unreadable"
    body: str
    printed: str | None = None


@dataclass
class TextCopy:
    header: dict[str, str]
    pages: list[Page]


def text_status(pages: list[Page]) -> str:
    if any(p.state == "unreadable" for p in pages):
        return "partial"
    if any(p.state == "scan" for p in pages):
        return "scan"
    return "text-layer"


# --- writing -----------------------------------------------------------------

def _marker(page: Page) -> str:
    if page.state not in STATES:
        raise TextCopyError("bad_state", f"page {page.number}: state must be one of {', '.join(STATES)}")
    out = f"[p.{page.number}"
    if page.printed is not None:
        if not re.fullmatch(_PRINTED, page.printed) or page.printed != page.printed.strip():
            raise TextCopyError("bad_printed", f"page {page.number}: the printed page number cannot be written in a marker")
        out += f" | printed {page.printed}"
    if page.state != "text":
        out += f" | {page.state}"
    return out + "]"


def _escape_body_line(line: str) -> str:
    return "\\" + line if _SHAPED_RE.fullmatch(line.rstrip()) else line


def render(tc: TextCopy) -> str:
    header = {**tc.header, "text_status": text_status(tc.pages)}
    lines = ["```yaml"]
    lines += [f"{key}: {json.dumps(str(header.get(key, '')), ensure_ascii=False)}" for key in HEADER_KEYS]
    lines += ["```", ""]
    for page in tc.pages:
        lines += [_marker(page), ""]
        body = _trim(page.body.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
        if body:
            lines += [_escape_body_line(line) for line in body] + [""]
    return "\n".join(lines).rstrip("\n") + "\n"


# --- reading -----------------------------------------------------------------

def _trim(lines: list[str]) -> list[str]:
    start, end = 0, len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return lines[start:end]


def _read_marker(line: str) -> Page | None:
    s = line.rstrip()
    m = _PLAIN_RE.fullmatch(s) or _DOCS_RE.fullmatch(s)
    if m is None:
        return None
    return Page(int(m.group(1)), m.group(3) or "text", "", m.group(2))


def _unescape_body_line(line: str) -> str:
    m = _SHAPED_RE.fullmatch(line.rstrip())
    return line[1:] if m and m.group(1) else line


def _split_header(lines: list[str]) -> tuple[str, list[str]]:
    start = next((i for i, line in enumerate(lines) if line.strip()), None)
    if start is None or lines[start].strip() != "```yaml":
        raise TextCopyError("no_header", "the text copy must open with a fenced ```yaml block")
    for end in range(start + 1, len(lines)):
        if lines[end].strip() == "```":
            return "\n".join(lines[start + 1:end]), lines[end + 1:]
    raise TextCopyError("no_header", "the ```yaml block is never closed with ```")


def parse(text: str) -> TextCopy:
    """Header and pages; raises TextCopyError (no_header, bad_header, stray_text, page_gap)."""
    if text.startswith("\ufeff"):
        text = text[1:]
    header_text, rest = _split_header(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    try:
        # BaseLoader keeps every scalar as text, as cards.py does.
        data = yaml.load(header_text, Loader=yaml.BaseLoader)
    except (yaml.YAMLError, RecursionError) as err:
        raise TextCopyError("bad_header", f"the yaml header does not parse: {err}") from None
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise TextCopyError("bad_header", "the yaml header must be a mapping of field: \"value\" lines")
    try:
        total = int(data["total_pages"])
    except (KeyError, ValueError):
        raise TextCopyError("bad_header", "the header needs a numeric total_pages") from None

    pages: list[Page] = []
    bodies: list[list[str]] = []
    for line in rest:
        marker = _read_marker(line)
        if marker is not None:
            pages.append(marker)
            bodies.append([])
        elif bodies:
            bodies[-1].append(_unescape_body_line(line))
        elif line.strip():
            raise TextCopyError("stray_text", "text before the first page marker")
    for page, body in zip(pages, bodies):
        page.body = "\n".join(_trim(body))
    if [p.number for p in pages] != list(range(1, total + 1)):
        raise TextCopyError("page_gap", f"the pages found are not exactly 1..{total} in order")
    return TextCopy(header=data, pages=pages)


# --- changing ----------------------------------------------------------------

def set_page(tc: TextCopy, number: int, body: str, state: str) -> TextCopy:
    """A copy of tc with one page's body and state replaced (state: scan or unreadable)."""
    if state not in ("scan", "unreadable"):
        raise TextCopyError("bad_state", 'state must be "scan" or "unreadable"')
    if not any(p.number == number for p in tc.pages):
        raise TextCopyError("no_such_page", f"the text copy has no page {number}")
    pages = [replace(p, body=body, state=state) if p.number == number else replace(p) for p in tc.pages]
    return TextCopy(header={**tc.header, "text_status": text_status(pages)}, pages=pages)


def set_identity(tc: TextCopy, record_id: str, source_path: str) -> TextCopy:
    """A copy of tc that belongs to another record: new id and source path."""
    return TextCopy(header={**tc.header, "id": record_id, "source": source_path},
                    pages=[replace(p) for p in tc.pages])
