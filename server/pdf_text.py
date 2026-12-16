"""PDF to a page-marked text copy, and page images, with PyMuPDF.

``convert`` turns a PDF into a ``TextCopy`` and lists the pages worth looking
at as images; ``render_page`` draws one page as a PNG. Both take bytes and
return values: no file or handoff I/O here.

The state of a page, decided in ``_state`` and nowhere else, in this order:

* no text: ``unreadable``;
* any glyph drawn invisibly (how a scanner writes its own reading of the
  image, or a signing tool its placeholder): ``unreadable``, and none of the
  page's text is kept;
* at least half of its glyphs under an image drawn after them (how some
  scanners store their reading behind the scan): ``unreadable``, none kept;
* images over at least half the page and fewer than 200 characters of text
  (a scan under a stamp line or a page number): ``unreadable``, its text kept;
* otherwise ``text``, the PDF's text as it stands.

``convert`` never gives ``scan``: that state means an agent read the page from
its image, and only ``set_page_text`` writes it. Code cannot tell what a page
shows; it refuses the PDF's text only where one of those two facts says the
text is a machine's reading stored with a picture.

``look_at`` is a wider hint than the state: every page listed under one of
``REASONS``, each in ``why``. Besides every ``unreadable`` page, it holds a
``text`` page with part of its text under a picture, whose text reads oddly,
that carries a sizeable image, a form field or an annotation (a pen mark, a
highlight, a note), that is rotated, or that MuPDF could not read cleanly.
``small_images`` lists the pages not on ``look_at`` that carry a small image
(a logo, a signature, a stamp, a pasted clipping). None of this changes a
page's state or its body.

The text of a page is sorted by position only when the page is not rotated:
the sort goes by the page as it lies before any rotation, so a rotated page
keeps the order the PDF itself gives its text, without the sort's layout.
"""

from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass

import pymupdf

from textcopy import Page, TextCopy, text_status

# MuPDF reports problems through pymupdf.message(), which writes to stdout by
# default: in a stdio MCP server that would corrupt the protocol stream.
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

IMAGE_SHARE = 0.5  # a page whose images cover at least this share is "mostly an image"
# A mostly-image page with less text than this is a scan under a few words of
# its own. Counted in the text as the PDF gives it, without the spaces and
# blank lines the layout sort adds between words far apart.
FEW_CHARS = 200
# A page with at least this share of its glyphs under an image drawn after
# them holds a scanner's reading behind the scan. On the archives measured the
# share is two-peaked: all or nothing on scans, under a half on every text page.
UNDER_SHARE = 0.5
LOOK_SHARE = 0.1  # images over more than this share make a text page worth a look; a logo stays under
# From this share of its glyphs under a later picture (and below UNDER_SHARE)
# a text page has an image drawn over part of its text: a signature or a stamp
# over a typed block. Below it, a signature across a few letters.
PART_UNDER_SHARE = 0.1
# A page of at least ODD_CHARS characters reads oddly with fewer than one space
# or line break per BREAK_EVERY characters (words run together), or with at
# least UNKNOWN_SHARE of them standing for a glyph the PDF does not name.
ODD_CHARS = 200
BREAK_EVERY = 25
UNKNOWN_SHARE = 0.05
_INVISIBLE = 3  # the "type" of a get_texttrace() span drawn in render mode 3
_IMAGE_STEPS = ("fill-image", "fill-imgmask")  # get_bboxlog() steps that draw a picture; the second is a one-bit stencil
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


# Why a page is on look_at, in this order. Each is said to the agent as it stands.
REASONS = (
    "not read yet: read it from the image",
    "an image is drawn over part of the text: go by the image",
    "the text reads oddly",
    "an image over part of the page may hold words the text lacks",
    "form fields: a choice may show only on the page",
    "a mark or note was added to the page",
    "stored rotated: a table may read out of order",
    "the PDF library could not read it cleanly",
)


@dataclass
class Converted:
    text_copy: TextCopy
    sha256: str
    size: int
    look_at: list[int]  # every page in why, in page order
    why: list[dict]  # {"reason", "pages"} in the order of REASONS, only reasons that have pages
    small_images: list[int]  # pages not on look_at that carry an image over a tenth of the page or less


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


def _glyphs(page: pymupdf.Page) -> tuple[int, int, int]:
    """(glyphs, hidden, under): how many glyphs the page draws, how many of them
    only invisibly, and how many of the visible ones lie under a later picture.

    A glyph is counted once, by what it is and where it stands: text drawn with
    fill and stroke comes twice in the trace. It is hidden when every span that
    draws it is invisible, and under when its origin lies inside the box of a
    picture whose step comes after every span that draws it. The trace's
    ``seqno`` and the position in ``get_bboxlog()`` count the same drawing
    steps, and both give positions in the same frame (the page before any
    rotation, shifted by its CropBox).
    """
    seen: dict[tuple, tuple[bool, int]] = {}  # (glyph, origin) -> (hidden so far, last step that draws it)
    for span in page.get_texttrace():
        invisible = span["type"] == _INVISIBLE
        for _, glyph, origin, _ in span["chars"]:
            hidden, last = seen.get((glyph, origin), (True, -1))
            seen[(glyph, origin)] = (hidden and invisible, max(last, span["seqno"]))
    if not seen:
        return 0, 0, 0
    pictures = [(step, pymupdf.Rect(box)) for step, (kind, box) in enumerate(page.get_bboxlog())
                if kind in _IMAGE_STEPS]

    def under(origin, last) -> bool:
        x, y = origin
        return any(step > last and box.x0 <= x <= box.x1 and box.y0 <= y <= box.y1 for step, box in pictures)

    hidden = sum(1 for h, _ in seen.values() if h)
    covered = sum(1 for (_, origin), (h, last) in seen.items() if not h and under(origin, last))
    return len(seen), hidden, covered


def _image_share(page: pymupdf.Page) -> float:
    """Share of the page its images cover, measured in the page as it lies before any rotation.

    ``get_image_info`` gives its boxes in that frame, and ``page.rect`` is the
    same page from (0, 0) with width and height swapped by a quarter turn.
    """
    size = (page.rect.width, page.rect.height)[::-1 if page.rotation % 180 else 1]
    boxes = [info["bbox"] for info in page.get_image_info()]
    return _covered_share(boxes, pymupdf.Rect(0, 0, *size))


def _state(text: str, plain: str, glyphs: tuple[int, int, int], image_share: float) -> tuple[str, bool]:
    """The page's state, and whether it keeps the PDF's text (the table in this module's docstring).

    ``plain`` is the text as the PDF gives it, without the layout sort's padding.
    """
    count, hidden, under = glyphs
    if not text:
        return "unreadable", True
    if hidden or (count and under / count >= UNDER_SHARE):
        return "unreadable", False
    if image_share >= IMAGE_SHARE and len(plain) < FEW_CHARS:
        return "unreadable", True
    return "text", True


def _reads_oddly(text: str) -> bool:
    """Words run together, or many characters stand for a glyph the PDF does not name
    (U+FFFD, or a private-use code point a font gave its own glyph)."""
    if len(text) < ODD_CHARS:
        return False
    breaks = text.count(" ") + text.count("\n")
    unknown = sum(1 for ch in text if ch == "\ufffd" or unicodedata.category(ch) == "Co")
    return breaks * BREAK_EVERY < len(text) or unknown >= UNKNOWN_SHARE * len(text)


def _hidden(doc: pymupdf.Document, widget) -> bool:
    """The form field's annotation carries the Hidden flag: the page does not show it."""
    kind, value = doc.xref_get_key(widget.xref, "F")
    return kind == "int" and bool(int(value) & pymupdf.PDF_ANNOT_IS_HIDDEN)


def _form_text(widgets: list) -> str:
    """The fields' values, where PyMuPDF gives one as text; a list box with several choices reads as empty."""
    lines = []
    for widget in widgets:
        value = widget.field_value
        if value in _EMPTY_VALUES or (value == "Off" and widget.field_type in _BOXES):
            continue
        lines.append(f"- {widget.field_name}: {value}")
    return "Form fields:\n" + "\n".join(lines) if lines else ""


def convert(pdf: bytes, record_id: str, source_path: str, made: str, plugin_version: str) -> Converted:
    doc = _open(pdf)
    try:
        pages, listed, small = [], [[] for _ in REASONS], []
        for index in range(doc.page_count):
            pymupdf.TOOLS.mupdf_warnings()  # read and so emptied: what is read below is about this page
            page = doc[index]
            number = index + 1
            turned = page.rotation != 0  # its text keeps the PDF's own order, without layout: worth a look
            text = page.get_text(sort=not turned).strip()
            image_share = _image_share(page)
            widgets = list(page.widgets())  # any form field makes the page worth a look
            marked = any(page.annots())  # so does anything added to the page; links and form fields are not among them
            # MuPDF's own words about reading the page; never shown, only counted.
            # Read before the trace below, which can warn about a sound page's fonts.
            complaints = pymupdf.TOOLS.mupdf_warnings()
            plain = text if turned or not text else page.get_text().strip()
            glyphs = _glyphs(page) if text else (0, 0, 0)
            state, keeps = _state(text, plain, glyphs, image_share)
            fields = _form_text([w for w in widgets if not _hidden(doc, w)])
            body = "\n\n".join(part for part in (text, fields) if part) if keeps else ""
            count, _, under = glyphs
            reasons = (
                state == "unreadable",
                bool(count) and PART_UNDER_SHARE <= under / count < UNDER_SHARE,
                keeps and _reads_oddly(plain),
                image_share > LOOK_SHARE,
                bool(widgets),
                marked,
                turned,
                bool(complaints),
            )
            for pages_of, applies in zip(listed, reasons):
                if applies:
                    pages_of.append(number)
            if not any(reasons) and image_share > 0:
                small.append(number)
            pages.append(Page(number, state, body))  # no printed page label in v1: the page number is the citation
    finally:
        doc.close()
        pymupdf.TOOLS.mupdf_warnings()  # emptied; a reset alone leaves a repeated warning waiting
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
    why = [{"reason": reason, "pages": numbers} for reason, numbers in zip(REASONS, listed) if numbers]
    look_at = sorted({number for numbers in listed for number in numbers})
    return Converted(TextCopy(header, pages), digest, len(pdf), look_at, why, small)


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
        pymupdf.TOOLS.mupdf_warnings()
