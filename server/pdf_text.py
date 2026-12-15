"""PDF to a page-marked text copy, and page images, with PyMuPDF.

``convert`` turns a PDF into a ``TextCopy`` and lists the pages worth looking
at as images; ``render_page`` draws one page as a PNG. Both take bytes and
return values: no file or handoff I/O here.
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
DPI = 150
MAX_SIDE = 2000  # pixels

# Form-field values that mean "not filled in" (an unticked box reads "Off").
_EMPTY_VALUES = (None, "", False, "Off")
_UNWRITABLE_IN_LABEL = ("|", "\\", "]")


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


def _printed(page: pymupdf.Page) -> str | None:
    """The printed page label, or None when it is absent, redundant or unwritable.

    A label is a convenience; the page number is the citation. PyMuPDF returns
    labels in PDF string syntax, so one with special characters arrives with
    backslashes, and is dropped like any other that cannot go in a marker.
    """
    label = page.get_label().strip()
    if not label or label == str(page.number + 1):
        return None
    if any(c in label for c in _UNWRITABLE_IN_LABEL) or len(label.splitlines()) != 1:
        return None
    return label


def _form_fields(page: pymupdf.Page) -> list[str]:
    lines = []
    for widget in page.widgets():
        if widget.field_value not in _EMPTY_VALUES:
            lines.append(f"- {widget.field_name}: {widget.field_value}")
    return lines


def convert(pdf: bytes, record_id: str, source_path: str, made: str, plugin_version: str) -> Converted:
    doc = _open(pdf)
    try:
        pages, look_at = [], []
        for page in doc:
            number = page.number + 1
            text = page.get_text(sort=True).strip()
            boxes = [info["bbox"] for info in page.get_image_info()]
            mostly_image = _covered_share(boxes, page.rect) >= IMAGE_SHARE
            if not text:
                state = "unreadable"
            elif mostly_image:
                state = "scan"
            else:
                state = "text"
            fields = _form_fields(page)
            body = text
            if fields:
                body = "\n\n".join(part for part in (text, "Form fields:\n" + "\n".join(fields)) if part)
            if mostly_image or state == "unreadable" or fields:
                look_at.append(number)
            pages.append(Page(number, state, body, _printed(page)))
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
