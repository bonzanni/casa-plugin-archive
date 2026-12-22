"""PDF to a page-marked text copy, and page images, with PyMuPDF.

``convert`` turns a PDF into a ``TextCopy`` and lists the pages worth looking
at as images; ``render_page`` draws one page, or its top or bottom half, as
large as a model takes an image in. Both take bytes and return values: no
file or handoff I/O here.

The state of a page, decided in ``_state`` and nowhere else, in this order:

* no text: ``unreadable``;
* any glyph drawn invisibly, in render mode 3 or with no opacity, its own
  or that of a group it may stand in (how a
  scanner writes its own reading of the image, or a signing tool its
  placeholder): ``unreadable``, and none of the
  page's text is kept;
* at least half of its glyphs under an image drawn after them (how some
  scanners store their reading behind the scan): ``unreadable``, none kept;
* images over at least half the page and fewer than 200 characters of text
  (a scan under a stamp line or a page number): ``unreadable``, its text kept;
* otherwise ``text``, the PDF's text as it stands.

``convert`` never gives ``scan``: that state means an agent read the page from
its image, and only ``set_page_text`` writes it. Code cannot tell what a page
shows; it refuses the PDF's text only where one of those two facts says the
text may be a machine's reading (a picture need not be on the page).

``look_at`` is a wider hint than the state: every page listed under one of
``REASONS``, each in ``why``. Besides every ``unreadable`` page, it holds a
``text`` page with part of its text under a picture, whose text reads oddly,
that carries a sizeable image, a form field or an annotation (a pen mark, a
highlight, a note), that is rotated, that MuPDF could not read cleanly,
or that uses text as a stencil.
``small_images`` lists the pages not on ``look_at`` that carry a small image
(a logo, a signature, a stamp, a pasted clipping). None of this changes a
page's state or its body.

The text of a page is sorted by position only when the page is not rotated:
the sort goes by the page as it lies before any rotation, so a rotated page
keeps the order the PDF itself gives its text, without the sort's layout.
"""

from __future__ import annotations

import hashlib
import math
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
# A page image is as large as current Claude models take one in without
# scaling it down: at most MAX_SIDE pixels on its long side and MAX_TILES
# visual tokens, ceil(w/28) * ceil(h/28). Never finer than the page needs:
WHOLE_DPI = 200  # a whole page
PART_DPI = 300  # its top or bottom half, for small print and a second reading of a figure
MAX_SIDE = 2576
MAX_TILES = 4784
_TILE = 28
MAX_BYTES = 3_500_000  # under the 5 MB base64 limit of the strictest API route
PARTS = ("top", "bottom")
_OVERLAP = 0.1  # the band of the page's height the two halves share: each reaches half of it past the middle
_JPEG_QUALITY = 90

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
    "text is used as a stencil: check which words show",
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
    """(glyphs, hidden, under): how many visible glyphs the page's text holds, how
    many glyphs are drawn invisibly, and how many of the visible ones lie under a
    later picture.

    A space is no glyph here: it shows nothing and hides nothing. A glyph is
    hidden when its span is invisible (render mode 3, or no opacity at all);
    where a transparency group is drawn with no opacity, every glyph counts as
    hidden.
    Hidden glyphs are counted wherever they stand and are never matched against
    visible ones: text extraction takes in a glyph that only reaches into the
    page, two fonts can give two characters one glyph number at one place, and
    a refused page costs one look at its image. A visible glyph is counted
    once, by its font, character and place, since text drawn with fill and
    stroke comes twice in the trace; it is one of the page's glyphs when its box
    reaches into the part of the page that shows (a CropBox can cut text off),
    and under when its origin lies inside the box of a picture whose step comes
    after every span that draws it. The trace's ``seqno`` and the position in
    ``get_bboxlog()`` count the same drawing steps, and both give positions in
    the same frame (the page before any rotation, shifted by its CropBox).
    """
    width, height = _size(page)
    hidden = 0
    seen: dict[tuple, tuple[int, bool]] = {}  # (font, character, glyph, origin) -> (last step that draws it, on the page)
    for span in page.get_texttrace():
        invisible = span["type"] == _INVISIBLE or span.get("opacity", 1) == 0
        for code, glyph, origin, box in span["chars"]:
            if code > 0 and chr(code).isspace():
                continue  # a space holds no reading: some word processors write theirs with no opacity
            if invisible:
                hidden += 1
                continue
            shows = box[2] > 0 and box[0] < width and box[3] > 0 and box[1] < height
            key = (span.get("font"), code, glyph, origin)
            last, on = seen.get(key, (-1, False))
            seen[key] = (max(last, span["seqno"]), on or shows)
    pictures = [(step, pymupdf.Rect(box)) for step, (kind, box) in enumerate(page.get_bboxlog())
                if kind in _IMAGE_STEPS] if seen else []

    def under(origin, last) -> bool:
        x, y = origin
        return any(step > last and box.x0 <= x <= box.x1 and box.y0 <= y <= box.y1 for step, box in pictures)

    count = sum(1 for _, on in seen.values() if on)
    if seen and not hidden and _clear_group(page):
        hidden = len(seen)  # which glyphs the group holds is not asked: none of the page's text is taken
    covered = sum(1 for (_, _, _, origin), (last, on) in seen.items() if on and under(origin, last))
    return count, hidden, covered


def _clear_group(page: pymupdf.Page) -> bool:
    """A transparency group is drawn on the page with no opacity at all: what it
    holds does not show, and the trace still gives its text an opacity of 1."""
    return any(item.get("type") == "group" and item.get("opacity") == 0 for item in page.get_drawings(extended=True))


def _size(page: pymupdf.Page) -> tuple[float, float]:
    """Width and height of the page as it lies before any rotation: ``page.rect``
    is the page as it shows, with the two swapped by a quarter turn."""
    return (page.rect.width, page.rect.height)[::-1 if page.rotation % 180 else 1]


def _image_share(page: pymupdf.Page) -> float:
    """Share of the page its images cover, measured in the page as it lies before any rotation.

    ``get_image_info`` gives its boxes in that frame, and ``page.rect`` is the
    same page from (0, 0) with width and height swapped by a quarter turn.
    """
    boxes = [info["bbox"] for info in page.get_image_info()]
    return _covered_share(boxes, pymupdf.Rect(0, 0, *_size(page)))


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
    flags = getattr(getattr(widget, "_annot", None), "flags", 0) or 0
    return bool(flags & pymupdf.PDF_ANNOT_IS_HIDDEN)


def _form_text(widgets: list) -> str:
    """The fields' values, where PyMuPDF gives one as text; a list box with several choices reads as empty."""
    lines = []
    for widget in widgets:
        value = widget.field_value
        if value in _EMPTY_VALUES or (value == "Off" and widget.field_type in _BOXES):
            continue
        lines.append(f"- {widget.field_name}: {value}")
    return "Form fields:\n" + "\n".join(lines) if lines else ""


def _page(doc: pymupdf.Document, index: int) -> pymupdf.Page:
    """Page ``index``, its /UserUnit taken as 1 where it is a number that is not
    positive, as viewers do: MuPDF gives a unit of 0 no size and turns a page with
    a negative one. Only the document in memory changes; it is never saved."""
    xref = doc.page_xref(index)
    kind, value = doc.xref_get_key(xref, "UserUnit")
    try:
        if kind == "xref":  # the number stored as an object of its own
            kind, value = "float", doc.xref_object(int(value.split()[0]), compressed=True)
        wrong = kind in ("int", "float") and float(value) <= 0
    except (ValueError, RuntimeError):  # no number there, or no such object: MuPDF reads the page as it is
        wrong = False
    if wrong:
        doc.xref_set_key(xref, "UserUnit", "1")
    return doc[index]


_CLIPPED = 64  # FZ_STEXT_CLIPPED in a span's "char_flags": the span cuts a shape for what is painted next


def _stencil(page: pymupdf.Page) -> bool:
    """Some of the page's words cut a shape instead of painting (render mode 7), or
    do both (modes 4 to 6, which the text then holds twice)."""
    return any(span.get("char_flags", 0) & _CLIPPED and span["text"].strip()
               for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]
               for line in block.get("lines", ()) for span in line["spans"])


def convert(pdf: bytes, record_id: str, source_path: str, made: str, plugin_version: str) -> Converted:
    doc = _open(pdf)
    try:
        pages, listed, small = [], [[] for _ in REASONS], []
        for index in range(doc.page_count):
            pymupdf.TOOLS.mupdf_warnings()  # read and so emptied: what is read below is about this page
            page = _page(doc, index)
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
                keeps and bool(text) and _stencil(page),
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


def _fits(width: int, height: int) -> bool:
    return max(width, height) <= MAX_SIDE and math.ceil(width / _TILE) * math.ceil(height / _TILE) <= MAX_TILES


def _zoom(area: pymupdf.Rect, dpi: int) -> float:
    """The largest zoom up to ``dpi`` at which ``area`` comes out inside the limits."""
    def fits(zoom: float) -> bool:
        return _fits(math.ceil(area.width * zoom), math.ceil(area.height * zoom))  # a pixel more, not less

    zoom = dpi / 72
    if fits(zoom):
        return zoom
    low, high = 0.0, zoom
    for _ in range(40):
        middle = (low + high) / 2
        low, high = (middle, high) if fits(middle) else (low, middle)
    return low


def _area(page: pymupdf.Page, part: str | None) -> pymupdf.Rect:
    """The whole page, or its top or bottom half, as the page shows; the two halves share a tenth of it.

    ``page.rect`` is the page as it shows (rotation and CropBox applied), and
    ``get_pixmap`` takes its ``clip`` in that frame.
    """
    shown = page.rect
    if part is None:
        return shown
    reach = shown.height * (0.5 + _OVERLAP / 2)
    if part == "top":
        return pymupdf.Rect(shown.x0, shown.y0, shown.x1, shown.y0 + reach)
    return pymupdf.Rect(shown.x0, shown.y1 - reach, shown.x1, shown.y1)


def render_page(pdf: bytes, page: int, part: str | None = None) -> tuple[bytes, str]:
    """Page ``page`` (from 1), or its ``part`` ("top" or "bottom"), as image bytes and their type ("png" or "jpeg").

    As large as the limits allow, up to WHOLE_DPI for a page and PART_DPI for a
    half, measured on the pixmap itself. At most MAX_BYTES: a PNG, else a JPEG,
    else both again at three quarters of the scale, until one fits.
    """
    if part is not None and part not in PARTS:
        raise PdfError("bad_part", 'part must be "top" or "bottom", or left out for the whole page.')
    doc = _open(pdf)
    try:
        if not 1 <= page <= doc.page_count:
            raise PdfError("no_such_page", f"This PDF has {doc.page_count} page{'' if doc.page_count == 1 else 's'}; there is no page {page}.")
        p = _page(doc, page - 1)
        area = _area(p, part)
        zoom = _zoom(area, PART_DPI if part else WHOLE_DPI)
        while True:
            pix = p.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=area if part else None)
            if not _fits(pix.width, pix.height):  # the pixmap is what the model gets, not the prediction
                zoom *= 0.99
                continue
            for kind in ("png", "jpeg"):
                data = pix.tobytes(kind, jpg_quality=_JPEG_QUALITY)
                if len(data) <= MAX_BYTES:
                    return data, kind
            zoom *= 0.75
    finally:
        doc.close()
        pymupdf.TOOLS.mupdf_warnings()
