"""Record cards: parse one, and report its mechanical problems.

A card is UTF-8 Markdown that opens with a fenced ``yaml`` header, then a
body with ``## Summary`` and ``## History``. ``check_card`` reports facts
only (quoting, list style, a key written twice, field shapes, vocabularies,
dates, names, size); it never raises on bad input and never rewrites anything.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass

import yaml
from yaml.events import (
    AliasEvent,
    CollectionEndEvent,
    CollectionStartEvent,
    MappingStartEvent,
    ScalarEvent,
    SequenceEndEvent,
    SequenceStartEvent,
)

import vocab

_ID = re.compile(vocab.ID_RE, re.ASCII)
_SLUG = re.compile(vocab.SLUG_RE, re.ASCII)
_FULL_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
_MONTH = re.compile(r"([0-9]{4})-([0-9]{2})")
_YEAR = re.compile(r"[0-9]{4}")
_NAME_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_SHA256 = re.compile(r"[0-9a-fA-F]{64}")
_ESCAPED = re.compile(r"\\([\[\]|#_*])")
_ESCAPED_ORDINAL = re.compile(r"(?<=[0-9])\\\.")

HEADINGS = ("Summary", "History")


@dataclass(frozen=True)
class Finding:
    level: str  # "problem" | "warning"
    code: str
    message: str


class CardError(Exception):
    """A card that cannot be read at all: ``no_header`` or ``bad_yaml``."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Card:
    header: dict
    body: str


def unescape(text: str) -> str:
    """Read the backslash escapes Google Docs adds as their literal character."""
    return _ESCAPED_ORDINAL.sub(".", _ESCAPED.sub(r"\1", text))


# --- reading -----------------------------------------------------------------

def _normalize(text: str) -> str:
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _split(text: str) -> tuple[str, str | None]:
    """Header text and body; body is None when the block is never closed."""
    lines = text.split("\n")
    start = next((i for i, line in enumerate(lines) if line.strip()), None)
    if start is None or lines[start].strip() != "```yaml":
        raise CardError("no_header", "the card must open with a fenced ```yaml block")
    for end in range(start + 1, len(lines)):
        if lines[end].strip() == "```":
            return "\n".join(lines[start + 1:end]), "\n".join(lines[end + 1:])
    return "\n".join(lines[start + 1:]), None


def _load(header_text: str) -> dict:
    try:
        # BaseLoader keeps every scalar as text: an unquoted date stays a
        # string, so one slip is one finding, not a cascade.
        data = yaml.load(header_text, Loader=yaml.BaseLoader)
    except (yaml.YAMLError, RecursionError) as err:
        raise CardError("bad_yaml", f"the yaml header does not parse: {err}") from None
    if not isinstance(data, dict):
        raise CardError("bad_yaml", "the yaml header must be a mapping of field: value lines")
    return data


def parse_card(text: str) -> Card:
    """Header and body of a card; raises CardError (no_header, bad_yaml)."""
    header_text, body = _split(_normalize(text))
    if body is None:
        raise CardError("bad_yaml", "the ```yaml block is never closed with ```")
    return Card(header=_load(header_text), body=body)


# --- checking ----------------------------------------------------------------

def _problem(code: str, message: str) -> Finding:
    return Finding("problem", code, message)


class _Frame:
    __slots__ = ("is_map", "is_flow", "expect_key", "key", "index", "keys")

    def __init__(self, is_map: bool, is_flow: bool):
        self.is_map = is_map
        self.is_flow = is_flow
        self.expect_key = True
        self.key = None
        self.index = 0
        self.keys = set()  # the keys this mapping has had so far


def _where(stack: list[_Frame]) -> str:
    out = ""
    for frame in stack:
        if frame.is_map:
            if frame.key is not None:
                out += ("." if out else "") + str(frame.key)
        else:
            out += f"[{frame.index}]"
    return out


def _style_findings(header_text: str) -> list[Finding]:
    """Quoting, list style, keys written twice and anchors, read from PyYAML's event stream.

    A stack of open collections tells whether a scalar is a key (exempt) or a
    value (must be double-quoted, ``style == '"'``). A flow collection
    (``flow_style is True``) is allowed only as the empty sequence ``[]``.
    A key a mapping already has is a problem: the loader keeps the last value
    and says nothing, so the other one would vanish. An anchor or an alias is
    a problem wherever it stands: a card says every key and value in full, and
    an alias used as a key is a second way to write a key twice.
    """
    events = list(yaml.parse(header_text, Loader=yaml.BaseLoader))
    unquoted: list[Finding] = []
    flows: list[Finding] = []
    twice: list[Finding] = []
    anchored = any(getattr(event, "anchor", None) is not None for event in events)
    stack: list[_Frame] = []
    flow_depth = 0

    def node_done():
        if stack:
            top = stack[-1]
            if top.is_map:
                top.expect_key = not top.expect_key
            else:
                top.index += 1

    for i, event in enumerate(events):
        is_key = bool(stack) and stack[-1].is_map and stack[-1].expect_key
        field = str(stack[0].key) if stack and stack[0].is_map else "header"
        if isinstance(event, CollectionEndEvent):
            frame = stack.pop()
            if frame.is_flow:
                flow_depth -= 1
            node_done()
        elif isinstance(event, AliasEvent):
            node_done()  # reported once, below
        elif isinstance(event, ScalarEvent):
            if is_key:
                top = stack[-1]
                top.key = event.value
                if top.key in top.keys:
                    twice.append(_problem(
                        f"duplicate_key:{top.key}",
                        f"{_where(stack)} is written twice, and only one value can stand: keep one line",
                    ))
                top.keys.add(top.key)
            elif stack and event.style != '"':
                unquoted.append(_problem(
                    f"unquoted_value:{field}",
                    f"{_where(stack)}: the value must be double-quoted, like \"...\"",
                ))
            node_done()
        elif isinstance(event, CollectionStartEvent):
            is_flow = event.flow_style is True
            empty_list = (isinstance(event, SequenceStartEvent)
                          and isinstance(events[i + 1], SequenceEndEvent))
            if is_flow and stack and not is_key and not empty_list and flow_depth == 0:
                flows.append(_problem(
                    f"flow_list:{field}",
                    f"{_where(stack)}: write lists in block style, one \"- item\" per line; "
                    "only an empty list may be written []",
                ))
            if is_flow:
                flow_depth += 1
            stack.append(_Frame(isinstance(event, MappingStartEvent), is_flow))
    anchors = [_problem("bad_yaml", "the header uses a YAML anchor (&name) or alias (*name): "
                                    "write every key and every value out in full")] if anchored else []
    return unquoted + flows + twice + anchors


def _allowed(value, allowed: frozenset) -> bool:
    return isinstance(value, str) and value in allowed


def _date_ok(value, *, partial: bool) -> bool:
    if not isinstance(value, str):
        return False
    if partial:
        if value == "unknown" or _YEAR.fullmatch(value):
            return True
        m = _MONTH.fullmatch(value)
        if m:
            return 1 <= int(m.group(2)) <= 12
    m = _FULL_DATE.fullmatch(value)
    if not m:
        return False
    try:
        datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return False
    return True


def _expected_name_date(header: dict) -> str | None:
    date = header.get("date")
    if not _date_ok(date, partial=True):
        return None
    if date == "unknown":
        if header.get("status") == "missing":
            filed = header.get("filed")
            return filed if _date_ok(filed, partial=False) else None
        return "undated"
    parts = date.split("-")
    return "-".join(parts + ["00"] * (3 - len(parts)))


def base_name(path: str) -> str:
    """The last part of a path, whichever way its slashes lean."""
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def _blank(value) -> bool:
    """Nothing there: absent, empty, or only spaces."""
    return value is None or (isinstance(value, str) and not value.strip())


def _not_a_pdf(fmt) -> bool:
    """A ``format`` that is given and names another kind of file than a PDF."""
    return isinstance(fmt, str) and bool(fmt.strip()) and fmt.strip().lower() != "application/pdf"


def _missing(header: dict, field: str) -> bool:
    if field == "files":
        return not isinstance(header.get("files"), list)
    return _blank(header.get(field))


def _shape_findings(header: dict) -> list[Finding]:
    """A list or a block where one value belongs, or the other way round.

    Only for the fields the baseline's table names: such a value would pass
    every other check and then be dropped from the index row without a word.
    """
    out: list[Finding] = []
    for field in vocab.ONE_VALUE:
        if field in header and not isinstance(header[field], str):
            out.append(_problem(f"bad_shape:{field}",
                                f"{field} must be one double-quoted value, not a list or a block of fields"))
    for field in vocab.LIST_FIELDS:
        value = header.get(field)
        if field in header and not (isinstance(value, list)
                                    and all(isinstance(item, str) and item.strip() for item in value)):
            out.append(_problem(f"bad_shape:{field}",
                                f"{field} must be a block-style list, one \"- \" line per value, "
                                "each one double-quoted value (or [] for none)"))
    return out


def _entry_findings(n: int, entry) -> list[Finding]:
    """Everything one entry of ``files`` must be: the baseline's ``files`` row, here and nowhere else.

    A block of fields, each holding one value. A ``role`` from the vocabulary.
    A ``path`` that ends in the file's name. What its role asks for: a
    ``text`` entry its ``text_status``, an ``original`` or ``partly-signed`` entry its ``format``,
    ``bytes`` and full ``sha256``, an ``original`` that is not a PDF its
    ``text_status`` "none". A value that is empty or only spaces is not
    there; a value of the wrong shape is reported as that, and as nothing else.
    """
    where = f"files[{n}]"
    if not isinstance(entry, dict):
        return [_problem("bad_shape:files", f"{where} must be a block of fields (role, path, ...), not a single value")]
    out = [_problem("bad_shape:files", f"{where}.{key} must be one double-quoted value")
           for key, value in entry.items() if not isinstance(value, str)]
    role, path = entry.get("role"), entry.get("path")
    if _blank(role):
        out.append(_problem("missing_field:files",
                            f"{where}: every file needs a role, one of " + ", ".join(sorted(vocab.ROLES))))
    if _blank(path) or (isinstance(path, str) and _blank(base_name(path))):
        out.append(_problem("missing_field:files",
                            f"{where}: every file needs a path, from the archive root to the file's own name"))
    if role == "text" and _blank(entry.get("text_status")):
        out.append(_problem("missing_field:text_status",
                            f"{where}: a text file needs text_status, one of "
                            + ", ".join(sorted(vocab.TEXT_STATUSES))))
    text_status = entry.get("text_status")
    only_none = role == "original" and _not_a_pdf(entry.get("format"))
    if only_none:
        # No page-marked copy can belong to it (``pdf_to_text`` reads PDFs only),
        # and "none" on the entry is what tells a reader so. Any other value is
        # one finding, with this message: the vocabulary's other words are wrong here.
        needs = f'{where}: an original that is not a PDF has no page-marked text, so it needs text_status "none"'
        if _blank(text_status):
            out.append(_problem("missing_field:text_status", needs))
        elif isinstance(text_status, str) and text_status != "none":
            out.append(_problem("bad_value:text_status", f"{needs}, not {text_status!r}"))
    for key, allowed in (("role", vocab.ROLES), ("text_status", vocab.TEXT_STATUSES)):
        value = entry.get(key)
        if key == "text_status" and only_none:
            continue
        if isinstance(value, str) and value.strip() and value not in allowed:
            out.append(_problem(f"bad_value:{key}",
                                f"{where}.{key} is {value!r}; expected one of: " + ", ".join(sorted(allowed))))
    if role in ("original", "partly-signed"):
        lacking = [key for key in ("format", "bytes") if _blank(entry.get(key))]
        sha = entry.get("sha256")
        if _blank(sha) or (isinstance(sha, str) and not _SHA256.fullmatch(sha)):
            lacking.append("sha256 (64 hex characters)")
        if lacking:
            code = "no_original" if role == "original" else "incomplete_stage"
            out.append(_problem(code, f"{where}: the {role} file lacks " + ", ".join(lacking)))
    return out


def _header_findings(header: dict) -> list[Finding]:
    out: list[Finding] = []
    # The value checks below read only the fields that hold one value: a field
    # with the wrong shape is one finding (bad_shape), not two.
    plain = {field: value for field, value in header.items() if isinstance(value, str)}

    # missing_field
    for field in vocab.REQUIRED:
        if _missing(header, field):
            what = "a block-style list (or [] for a missing record)" if field == "files" else "a value"
            out.append(_problem(f"missing_field:{field}", f"{field} is required: give it {what}"))
    language = plain.get("language")
    if not _missing(plain, "language") and language not in ("en", "unknown") and _missing(header, "title_en"):
        out.append(_problem("missing_field:title_en",
                            "title_en is required when language is not \"en\": give an English gloss of the title"))

    # bad_shape
    out.extend(_shape_findings(header))

    # bad_value
    for field, allowed in (("type", vocab.TYPES), ("status", vocab.STATUSES), ("access", vocab.ACCESS)):
        value = plain.get(field)
        if field == "access" and value == "":
            continue
        if not _missing(plain, field) and not _allowed(value, allowed):
            out.append(_problem(f"bad_value:{field}",
                                f"{field} is {value!r}; expected one of: " + ", ".join(sorted(allowed))))

    # unknown_retention
    retention = plain.get("retention")
    if not _missing(plain, "retention") and not _allowed(retention, vocab.RETENTION):
        out.append(Finding("warning", "unknown_retention",
                           f"retention {retention!r} is not a baseline class ("
                           + ", ".join(sorted(vocab.RETENTION))
                           + "); fine if the GUIDE adds it"))

    # bad_id
    id_ = plain.get("id")
    if not _missing(plain, "id") and not _ID.fullmatch(id_):
        out.append(_problem("bad_id", f"id {id_!r} must look like \"th-91be07\" "
                                      "(prefix, hyphen, 6+ lowercase hex) or \"th-x261215a\" for a placeholder"))

    # bad_date
    for field, partial in (("date", True), ("status_as_of", False), ("filed", False)):
        if not _missing(plain, field) and not _date_ok(plain[field], partial=partial):
            expected = ("a real YYYY-MM-DD, YYYY-MM, YYYY or \"unknown\"" if partial
                        else "a real YYYY-MM-DD")
            out.append(_problem(f"bad_date:{field}", f"{field} is {plain[field]!r}; expected {expected}"))

    # files: a missing record has none; any other has entries, one of them the original
    files = header.get("files")
    if isinstance(files, list):
        if header.get("status") == "missing":
            if files:
                out.append(_problem("files_on_missing",
                                    "a missing record has no files: write files: []"))
        else:
            for n, entry in enumerate(files):
                out.extend(_entry_findings(n, entry))
            originals = sum(isinstance(entry, dict) and entry.get("role") == "original" for entry in files)
            if originals != 1:
                code = "no_original" if not originals else "multiple_originals"
                out.append(_problem(code, 'files needs exactly one entry with role "original"'))
    return out


def _name_findings(header: dict, file_name: str) -> list[Finding]:
    name = base_name(file_name)
    form = "{date}_{slug}_{id}.md: the date as YYYY-MM-DD or \"undated\", a slug of a-z 0-9 - (at most 40), the id"
    parts = name[:-3].split("_") if name.endswith(".md") else []
    if len(parts) != 3:
        return [_problem("bad_name", f"file name {name!r} must be {form}")]
    date_part, slug, name_id = parts
    if not ((date_part == "undated" or _NAME_DATE.fullmatch(date_part))
            and _SLUG.fullmatch(slug) and _ID.fullmatch(name_id)):
        return [_problem("bad_name", f"file name {name!r} must be {form}")]
    out = []
    if name_id != header.get("id"):
        out.append(_problem("name_mismatch",
                            f"file name id {name_id!r} differs from the header id {header.get('id')!r}"))
    expected = _expected_name_date(header)
    if expected is not None and date_part != expected:
        out.append(_problem("name_mismatch",
                            f"file name date part {date_part!r} should be {expected!r} for date "
                            f"{header.get('date')!r}"))
    return out


def _heading_findings(body: str) -> list[Finding]:
    lines = {line.rstrip() for line in unescape(body).split("\n")}
    return [_problem(f"missing_heading:{name}", f"the body needs a \"## {name}\" heading")
            for name in HEADINGS if f"## {name}" not in lines]


def _history_findings(body: str) -> list[Finding]:
    pending: dict[str, int] = {}
    in_history = False
    for line in unescape(body).splitlines():
        if line.startswith("## "):
            in_history = line.rstrip() == "## History"
        if not in_history:
            continue
        fields = line.split("|", 3)
        if len(fields) != 4:
            continue
        verb, note = fields[2].strip(), fields[3].lstrip()
        if note.startswith("under way:"):
            pending[verb] = pending.get(verb, 0) + 1
        elif note.startswith("done:") and pending.get(verb):
            pending[verb] -= 1
    return [Finding("warning", "change_unfinished",
                    f"History: a {verb} change is under way and not done; finish it before anything else "
                    "changes this card (SKILL, A change in several writes)")
            for verb, count in pending.items() if count]


def check_card(text: str, file_name: str | None = None) -> list[Finding]:
    """Mechanical problems and warnings of a card, in a stable order."""
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode("utf-8", errors="replace")
    if not isinstance(text, str):
        return [_problem("no_header", "the card is not text")]
    normalized = _normalize(text)
    try:
        header_text, body = _split(normalized)
    except CardError as err:
        return [_problem(err.code, err.message)]

    out: list[Finding] = []
    if text.startswith("\ufeff"):
        out.append(_problem("bom", "save the card as UTF-8 without a byte-order mark"))
    if "\r" in text:
        out.append(_problem("crlf", "use LF line ends, not CRLF"))

    header = None
    if body is None:
        out.append(_problem("bad_yaml", "the ```yaml block is never closed with ```"))
    else:
        try:
            header = _load(header_text)
        except CardError as err:
            out.append(_problem(err.code, err.message))

    if header is not None:
        out.extend(_style_findings(header_text))
        out.extend(_header_findings(header))
        out.extend(_heading_findings(body))
        if file_name is not None:
            out.extend(_name_findings(header, file_name))
    elif body is not None:
        out.extend(_heading_findings(body))

    if body is not None:
        out.extend(_history_findings(body))
    if len(_without_history(text).encode("utf-8", errors="replace")) > vocab.CARD_WARN_BYTES:
        out.append(Finding("warning", "too_big",
                           f"the card is over {vocab.CARD_WARN_BYTES} bytes without its History; shorten the summary"))
    return out


def _without_history(text: str) -> str:
    """The card up to its ``## History`` heading, also as Google Docs escapes it.

    The size limit is about how much a reader must take in to know the record;
    the History only grows, and no keeper should cut a Summary to record a
    correction. A card without the heading is measured whole.
    """
    at = 0
    for line in text.split("\n"):
        if unescape(line).rstrip() == "## History":
            return text[:at]
        at += len(line) + 1
    return text
