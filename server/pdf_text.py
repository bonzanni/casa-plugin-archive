"""PDF to a page-marked text copy, and page images, with PyMuPDF.

``convert`` turns a PDF into a ``TextCopy`` and lists the pages worth looking
at as images; ``render_page`` draws one page as a PNG. Both take bytes and
return values: no file or handoff I/O here.

The state of a page, decided in ``_state`` and nowhere else:

* no text: ``unreadable``;
* text that is invisible (how a scanner writes its own reading of the image),
  or a page that is mostly an image: ``scan``;
* otherwise ``text``.

``look_at`` is a wider hint than the state: every ``unreadable`` and ``scan``
page, and also a ``text`` page that carries a sizeable image or filled form
fields, or that MuPDF could not read cleanly.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import pymupdf

from textcopy import Page, TextCopy, text_status

# MuPDF reports problems through pymupdf.message(), which writes to stdout by
# default: in a stdio MCP server that would corrupt the protocol stream.
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

IMAGE_SHARE = 0.5  # a page whose images cover at least this share is "mostly an image"
# A page with at least this share of its characters in PDF text render mode 3
# (invisible) is a scanner's text layer. Not 1.0: a scan may carry a visible
# stamp or page number; a hidden watermark on a page of real text stays far below.
INVISIBLE_SHARE = 0.9
LOOK_SHARE = 0.1  # images over more than this share make a text page worth a look; a logo stays under
_INVISIBLE = 3  # the "type" of a get_texttrace() span drawn in render mode 3
DPI = 150
MAX_SIDE = 2000  # pixels

# Form-field values that mean "not filled in". A box that is not ticked reads
# "Off"; in a text field "Off" is something a person typed.
_EMPTY_VALUES = (None, "", False)
_BOXES = (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON)


class PdfError(Exception):
    """A PDF that cannot be read; ``code`` says why, the message says it plainly."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Converted:
    text_copy: TextCopy
    sha256: str
    size: int
    look_at: list[int]


def _open(pdf: bytes) -> pymupdf.Document:
    try:
        doc = pymupdf.open(stream=pdf, filetype="pdf")
    except (pymupdf.FileDataError, ValueError):
        raise PdfError("not_a_pdf", "This file is not a PDF.") from None
    if doc.needs_pass:
        doc.close()
        raise PdfError("needs_password", "This PDF is password-protected, so it cannot be read.")
    if doc.page_count == 0:
        doc.close()
        raise PdfError("no_pages", "This PDF has no pages.")
    return doc


def _covered_share(rects: list[pymupdf.Rect], page: pymupdf.Rect) -> float:
    """Share of ``page`` covered by the union of ``rects`` (overlaps counted once)."""
    boxes = []
    for r in rects:
        r = pymupdf.Rect(r) & page
        if not r.is_empty:
            boxes.append(r)
    if not boxes or page.is_empty:
        return 0.0
    xs = sorted({x for b in boxes for x in (b.x0, b.x1)})
    area = 0.0
    for left, right in zip(xs, xs[1:]):
        spans = sorted((b.y0, b.y1) for b in boxes if b.x0 <= left and b.x1 >= right)
        covered, top, bottom = 0.0, None, None
        for y0, y1 in spans:
            if bottom is None or y0 > bottom:
                if bottom is not None:
                    covered += bottom - top
                top, bottom = y0, y1
            else:
                bottom = max(bottom, y1)
        if bottom is not None:
            covered += bottom - top
        area += (right - left) * covered
    return area / page.get_area()


def _invisible_share(page: pymupdf.Page) -> float:
    """Share of the page's drawn characters that are invisible (render mode 3)."""
    hidden = total = 0
    for span in page.get_texttrace():
        total += len(span["chars"])
        if span["type"] == _INVISIBLE:
            hidden += len(span["chars"])
    return hidden / total if total else 0.0


def _image_share(page: pymupdf.Page) -> float:
    """Share of the page its images cover, the same at every rotation.

    ``get_image_info`` gives boxes in the page's unrotated coordinates and
    ``page.rect`` is the rotated page, so the page is turned back first.
    """
    boxes = [info["bbox"] for info in page.get_image_info()]
    return _covered_share(boxes, page.rect * page.derotation_matrix)


def _state(text: str, invisible_share: float, image_share: float) -> str:
    if not text:
        return "unreadable"
    if invisible_share >= INVISIBLE_SHARE or image_share >= IMAGE_SHARE:
        return "scan"
    return "text"


def _label_rules(doc: pymupdf.Document) -> list[tuple[int, str]]:
    """The PDF's page-label rules as (first page index, rule as MuPDF prints it).

    The unparsed rules, on purpose: ``doc.get_page_labels()`` splits a rule on
    "/", so it reads the prefix "(A/B-)" as "A" and "(/x-)" as none at all.
    """
    return sorted(doc._get_page_labels())


def _printed(page: pymupdf.Page, rules: list[tuple[int, str]]) -> str | None:
    """The printed page label, or None unless it can be trusted.

    A label is a convenience; the page number is the citation. PyMuPDF
    mis-decodes label prefixes, so a label is kept only when the rule for its
    page has no prefix entry (plain decimal, roman or letter numbering) and the
    label is ASCII letters and digits, which no marker and no Google Docs
    escape can change. (A rule that names its "/Type /PageLabel" is dropped as
    well: PyMuPDF reads that as a prefix.)
    """
    rule = next((text for first, text in reversed(rules) if first <= page.number), None)
    if rule is None or "/P" in rule:
        return None
    label = page.get_label()
    if not (label.isascii() and label.isalnum()) or label == str(page.number + 1):
        return None
    return label


def _form_fields(page: pymupdf.Page) -> list[str]:
    lines = []
    for widget in page.widgets():
        value = widget.field_value
        if value in _EMPTY_VALUES or (value == "Off" and widget.field_type in _BOXES):
            continue
        lines.append(f"- {widget.field_name}: {value}")
    return lines


def convert(pdf: bytes, record_id: str, source_path: str, made: str, plugin_version: str) -> Converted:
    doc = _open(pdf)
    try:
        pages, look_at = [], []
        rules = _label_rules(doc)
        for index in range(doc.page_count):
            pymupdf.TOOLS.reset_mupdf_warnings()  # so what is read below is about this page
            page = doc[index]
            number = index + 1
            text = page.get_text(sort=True).strip()
            image_share = _image_share(page)
            state = _state(text, _invisible_share(page), image_share)
            fields = _form_fields(page)
            body = text
            if fields:
                body = "\n\n".join(part for part in (text, "Form fields:\n" + "\n".join(fields)) if part)
            complaints = pymupdf.TOOLS.mupdf_warnings()  # MuPDF's own words; never shown, only counted
            if state != "text" or image_share > LOOK_SHARE or fields or complaints:
                look_at.append(number)
            pages.append(Page(number, state, body, _printed(page, rules)))
    finally:
        doc.close()
        pymupdf.TOOLS.reset_mupdf_warnings()  # the store only grows otherwise
    digest = hashlib.sha256(pdf).hexdigest()
    header = {
        "id": record_id,
        "source": source_path,
        "source_sha256": digest,
        "total_pages": str(len(pages)),
        "text_status": text_status(pages),
        "converter": f"casa-archive {plugin_version} (PyMuPDF {pymupdf.VersionBind})",
        "made": made,
    }
    return Converted(TextCopy(header, pages), digest, len(pdf), look_at)


def render_page(pdf: bytes, page: int) -> bytes:
    """Page ``page`` (from 1) as a PNG at 150 dpi, scaled down so the long side is at most 2000 px."""
    doc = _open(pdf)
    try:
        if not 1 <= page <= doc.page_count:
            raise PdfError("no_such_page", f"This PDF has {doc.page_count} page{'' if doc.page_count == 1 else 's'}; there is no page {page}.")
        p = doc[page - 1]
        zoom = min(DPI / 72, MAX_SIDE / max(p.rect.width, p.rect.height))
        return p.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
    finally:
        doc.close()
        pymupdf.TOOLS.reset_mupdf_warnings()
