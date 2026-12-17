"""Builders for fictional archive content used across the tests.

Every name here is invented; no real personal data.
"""

SHA256 = "91be074c2d8e1f0a9b4c2d8e1f0a9b4c2d8e1f0a9b4c2d8e1f0a9b4c2d8e1f0a"

# Header fields whose override is already YAML (a list), written as given.
LIST_FIELDS = frozenset({"parties", "files", "replaces", "replaced_by", "related"})

_DEFAULT_HEADER = {
    "id": '"th-91be07"',
    "title": '"Share Purchase Agreement relating to Target B.V."',
    "type": '"contract"',
    "date": '"2026-06-30"',
    "status": '"final"',
    "status_as_of": '"2026-12-14"',
    "language": '"en"',
    "parties": '\n  - "Test Holding B.V."\n  - "Buyer Ltd"',
    "entity": '"Test Holding B.V."',
    "original_held_by": '"this file"',
    "retention": '"review"',
    "filed": '"2026-12-14"',
    "filed_by": '"keeper"',
    "files": (
        '\n  - role: "original"'
        '\n    path: "50-Contracts/2026-06-30_share-purchase-agreement_th-91be07.pdf"'
        '\n    format: "application/pdf"'
        '\n    pages: "12"'
        '\n    bytes: "48213"'
        f'\n    sha256: "{SHA256}"'
        '\n  - role: "text"'
        '\n    path: "50-Contracts/_records/2026-06-30_share-purchase-agreement_th-91be07.text.md"'
        '\n    text_status: "text-layer"'
    ),
}


def _unquoted(rendered: str) -> str:
    return rendered[1:-1] if rendered.startswith('"') else rendered


def card(**changes) -> str:
    """A valid fictional record card, with header fields replaced.

    A string value is written double-quoted; for list fields (``files``,
    ``parties``, ...) the string is already YAML and is written as given.
    ``None`` removes the field. New fields go in before ``files``.
    """
    header = dict(_DEFAULT_HEADER)
    for key, value in changes.items():
        if value is None:
            header.pop(key, None)
            continue
        rendered = value if key in LIST_FIELDS else f'"{value}"'
        if key not in header:
            files = header.pop("files", None)
            header[key] = rendered
            if files is not None:
                header["files"] = files
        else:
            header[key] = rendered
    lines = []
    for key, rendered in header.items():
        sep = "" if rendered.startswith("\n") else " "
        lines.append(f"{key}:{sep}{rendered}")
    title = _unquoted(header.get("title", '"untitled"'))
    return (
        "```yaml\n"
        + "\n".join(lines)
        + "\n```\n\n"
        + f"# {title}\n\n"
        + "## Summary\n\n"
        + "Sale of all shares in Target B.V. by Test Holding B.V. to Buyer Ltd, "
        + "signed on 30 June 2026 [p.1]. Completion is conditional on merger "
        + "clearance [p.1].\n\n"
        + "## History\n\n"
        + "- 2026-12-14 | keeper | file | filed from _inbox\n"
    )


def missing_card() -> str:
    """A valid record for a document that is not held as a file."""
    return card(id="th-x261215a", status="missing", files="[]",
                original_held_by="paper: safe at home")


_INDEX_DATE = "2026-12-15"


def index_with(rows: int, pad_to_bytes: int | None = None) -> str:
    """A complete, valid INDEX.md text with ``rows`` records (distinct ids).

    ``pad_to_bytes`` lengthens the first title until the text is at least
    that many bytes.
    """
    def row(n: int, extra: str = "") -> str:
        return (f"| th-{n:06x} | 2026-06-30 | Agreement {n}{extra} | contract | final "
                f"| Test Holding B.V. | agreement-{n}.pdf |")

    def build(extra: str) -> str:
        records = [row(n, extra if n == 1 else "") for n in range(1, rows + 1)]
        return "\n".join([
            "# 50-Contracts · Contracten",
            "",
            f"Generated from _records/ · as of {_INDEX_DATE} · {rows} records · baseline v1",
            "",
            "| ID | Date | Title | Type | Status | Parties | File |",
            "|---|---|---|---|---|---|---|",
            *records,
            "",
        ])

    text = build("")
    if pad_to_bytes is not None and rows:
        short = pad_to_bytes - len(text.encode("utf-8"))
        if short > 0:
            text = build(" " + "x" * (short - 1))
    return text


# --- PDFs, generated in code (no PDF or image file is ever kept in the repo) --

import random  # noqa: E402

import pymupdf  # noqa: E402  (tests/conftest.py puts server/vendor on the path)

_W, _H = 595.3, 841.9  # A4 in points


def _doc_bytes(doc) -> bytes:
    try:
        return doc.tobytes()
    finally:
        doc.close()


def text_pdf(pages: list[str]) -> bytes:
    """One page per string, the string as ordinary visible text."""
    doc = pymupdf.open()
    for text in pages:
        doc.new_page(width=_W, height=_H).insert_text((72, 100), text)
    return _doc_bytes(doc)


def _grey_pixmap() -> pymupdf.Pixmap:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 85), False)
    pix.clear_with(220)
    return pix


def scan_pdf(pages: int, hidden_text: str | None = None) -> bytes:
    """Pages that are each one full-page image, as a scanner makes them.

    ``hidden_text`` is drawn on every page in render mode 3 (invisible): the
    way a scanner's own OCR layer looks.
    """
    doc = pymupdf.open()
    pix = _grey_pixmap()
    for _ in range(pages):
        page = doc.new_page(width=_W, height=_H)
        page.insert_image(page.rect, pixmap=pix, keep_proportion=False)
        if hidden_text is not None:
            page.insert_text((72, 100), hidden_text, render_mode=3)
    return _doc_bytes(doc)


def images_pdf(boxes: list[tuple[float, float, float, float]]) -> bytes:
    """One page with a line of visible text and one image per box.

    Boxes are fractions of the page (x0, y0, x1, y1) and may reach past its edge.
    """
    doc = pymupdf.open()
    page = doc.new_page(width=_W, height=_H)
    pix = _grey_pixmap()
    for x0, y0, x1, y1 in boxes:
        page.insert_image(pymupdf.Rect(x0 * _W, y0 * _H, x1 * _W, y1 * _H), pixmap=pix, keep_proportion=False)
    page.insert_text((72, _H * 0.7), "Aanslag 2025")
    return _doc_bytes(doc)


def form_pdf(values: dict[str, str | bool]) -> bytes:
    """One page with a label and one field per item, filled with its value:
    a text field for a string, a check box for True (ticked) or False."""
    doc = pymupdf.open()
    page = doc.new_page(width=_W, height=_H)
    page.insert_text((72, 72), "Aangifte")
    for i, (name, value) in enumerate(values.items()):
        widget = pymupdf.Widget()
        widget.field_type = (pymupdf.PDF_WIDGET_TYPE_CHECKBOX if isinstance(value, bool)
                             else pymupdf.PDF_WIDGET_TYPE_TEXT)
        widget.field_name = name
        widget.field_value = value
        widget.rect = pymupdf.Rect(200, 100 + 40 * i, 450, 125 + 40 * i)
        page.add_widget(widget)
    return _doc_bytes(doc)


def raw_pdf(pages: list[tuple[int, int, int, str]], catalog: str = "", widget: str = "", page: str = "",
            annot: str = "") -> bytes:
    """A PDF written by hand, object by object: no PyMuPDF call builds it, so it
    does not share a blind spot with the converter.

    Each page is (width, height, rotate, content stream). A content stream may
    use the font ``/F`` (Helvetica), the image ``/I`` (2 x 2 grey pixels,
    drawn into the unit square) and the stencil ``/M`` (a 2 x 2 one-bit image
    mask, as some scan compressors store a page). ``catalog`` is extra catalog entries, such as
    ``/PageLabels``; ``widget`` is one form-field dictionary, put on every page;
    ``page`` is extra entries for every page, such as ``/UserUnit 4``; ``annot`` is
    one annotation dictionary that is not a form field, put on every page.
    """
    def stream(data: str, entries: str = "") -> str:
        return f"<< {entries} /Length {len(data)} >>\nstream\n{data}\nendstream"

    form = " /AcroForm << /Fields [5 0 R] /DA (/F 12 Tf 0 g) /DR << /Font << /F 3 0 R >> >> >>" if widget else ""
    kids = " ".join(f"{6 + 2 * i} 0 R" for i in range(len(pages)))
    objects = [
        f"<< /Type /Catalog /Pages 2 0 R {catalog}{form} >>",
        f"<< /Type /Pages /Count {len(pages)} /Kids [{kids}] >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        stream("00FF00FF>", "/Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray "
                            "/BitsPerComponent 8 /Filter /ASCIIHexDecode"),
        widget or annot or "null",
    ]
    mask = 6 + 2 * len(pages)  # the stencil comes after the pages, so their numbers stay as they were
    for i, (width, height, rotate, content) in enumerate(pages):
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Rotate {rotate} "
                       f"/Resources << /Font << /F 3 0 R >> /XObject << /I 4 0 R /M {mask} 0 R >> >> "
                       f"/Contents {7 + 2 * i} 0 R{' /Annots [5 0 R]' if widget or annot else ''} {page} >>")
        objects.append(stream(content))
    objects.append(stream("40C0>", "/Type /XObject /Subtype /Image /Width 2 /Height 2 /ImageMask true "
                                   "/BitsPerComponent 1 /Filter /ASCIIHexDecode"))
    out, offsets = "%PDF-1.7\n", []
    for n, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n"
    out += (f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
            + "".join(f"{o:010} 00000 n \n" for o in offsets)
            + f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF\n")
    return out.encode("ascii")


# --- pages whose text is stored with a picture of the page (raw_pdf, 600 x 800) --

_CLAUSE = "The parties agree to the terms below and sign this page"


def line(text: str, y: float, mode: int = 0, x: float = 20, size: float = 10) -> str:
    """One line of text at x y (PDF units, from the bottom left); mode is the
    text render mode: 0 fill, 2 fill and stroke, 3 invisible."""
    return f"BT /F {size} Tf {mode} Tr {x} {y} Td ({text}) Tj ET "


def clauses(count: int, mode: int = 0, top: float = 760, first: int = 0) -> str:
    """``count`` lines of 58 characters, each with its own number, 14 apart going down."""
    return "".join(line(f"{first + n:02d} {_CLAUSE}", top - 14 * n, mode) for n in range(count))


def picture(x0: float, y0: float, x1: float, y1: float, stencil: bool = False) -> str:
    """The grey image, or the one-bit stencil, drawn into that box."""
    return f"q {x1 - x0} 0 0 {y1 - y0} {x0} {y0} cm /{'M' if stencil else 'I'} Do Q "


def full_picture(strips: int = 1, stencil: bool = False) -> str:
    """A picture over the whole 600 x 800 page, in ``strips`` bands, as some scanners store one."""
    return "".join(picture(0, 800 * k / strips, 600, 800 * (k + 1) / strips, stencil) for k in range(strips))


def under_picture_pdf(strips: int = 1, stencil: bool = False, extras: bool = False,
                      rotate: int = 0, page: str = "") -> bytes:
    """Ordinary text (five lines, 290 characters) drawn first, then a picture over
    the whole page: how some scanners store their reading behind the scan.

    ``extras`` adds what shifts a count by a glyph or two: a space placed on its
    own after the picture, and a small glyph whose origin is the page's corner.
    """
    content = clauses(5) + (line("x", 0, x=0, size=4) if extras else "") + full_picture(strips, stencil)
    if extras:
        content += line(" ", 400, x=300)
    return raw_pdf([(600, 800, rotate, content)], page=page)


def stamped_under_picture_pdf() -> bytes:
    """Three lines (174 glyphs) under a full-page picture, then a stamp of two
    lines (116 glyphs) in fill-and-stroke on top: 60 % of the glyphs are under
    the picture, but only 43 % of the trace's entries, since a fill-and-stroke
    glyph comes twice."""
    return raw_pdf([(600, 800, 0, clauses(3) + full_picture() + clauses(2, mode=2, top=300, first=50))])


def part_scan_pdf() -> bytes:
    """A page that is part text and part scan: three visible lines above, a
    picture over the lower half with a scanner's invisible reading of it."""
    content = clauses(3) + picture(0, 0, 600, 400) + clauses(3, mode=3, top=300, first=10)
    return raw_pdf([(600, 800, 0, content)])


def statement_pdf() -> bytes:
    """A bank statement: a background picture over the page drawn first, then
    six lines (348 characters) of the PDF's own text on top of it."""
    return raw_pdf([(600, 800, 0, full_picture() + clauses(6))])


def mostly_picture_pdf() -> bytes:
    """A scan with one short line of the PDF's own on top: a page number."""
    return raw_pdf([(600, 800, 0, full_picture() + line("Page 1 of 3", 30))])


def spread_words_pdf() -> bytes:
    """A scan with seven totals of its own spread over it, label left and
    amount right: 125 characters of text, which the layout sort pads to 596."""
    rows = "".join(line("Total 1234", 700 - 100 * i) + line("EUR 99", 700 - 100 * i, x=520) for i in range(7))
    return raw_pdf([(600, 800, 0, full_picture() + rows)])


def signing_placeholder_pdf() -> bytes:
    """A signature page of real text that holds a signing tool's hidden placeholder."""
    return raw_pdf([(600, 800, 0, clauses(5) + line("sig1_signer_placeholder", 200, mode=3))])


def form_field(name: str, value: str, flags: int) -> str:
    """A text form field; annotation flag 2 hides it, 4 prints it."""
    return (f"<< /Type /Annot /Subtype /Widget /FT /Tx /F {flags} /Rect [20 200 200 230] "
            f"/T ({name}) /V ({value}) /DA (/F 12 Tf 0 g) >>")


def noise_pdf() -> bytes:
    """One A4 page that is a picture of random coloured pixels, finer than any
    rendering of it: a PNG of the page cannot be made smaller than its pixels."""
    width, height = 1700, 2400
    pix = pymupdf.Pixmap(pymupdf.csRGB, width, height, random.Random(7).randbytes(width * height * 3), False)
    doc = pymupdf.open()
    page = doc.new_page(width=_W, height=_H)
    page.insert_image(page.rect, pixmap=pix, keep_proportion=False)
    return _doc_bytes(doc)


def encrypted_pdf() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=_W, height=_H).insert_text((72, 100), "Aanslag 2025")
    try:
        return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
    finally:
        doc.close()


def empty_pdf() -> bytes:
    """A well-formed PDF with no pages (PyMuPDF refuses to save one, so it is written by hand)."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [] /Count 0 >>"]
    out = bytearray(b"%PDF-1.7\n")
    offsets = []
    for n, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def group_pdf(alpha: float) -> bytes:
    """A line of the PDF's own text, and a second line inside a transparency
    group drawn with opacity ``alpha``: at 0 the group's text does not show."""
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=400)
    page.insert_text((40, 40), "Statement of account")
    font = page.get_fonts()[0][0]
    form = doc.get_new_xref()
    doc.update_object(form, "<< /Type /XObject /Subtype /Form /BBox [0 0 400 400] /Group << /S /Transparency /I true "
                            f"/CS /DeviceRGB >> /Resources << /Font << /F1 {font} 0 R >> >> >>")
    doc.update_stream(form, b"BT /F1 12 Tf 40 300 Td (Payment due EUR 9000) Tj ET", new=True)
    state = doc.get_new_xref()
    doc.update_object(state, f"<< /Type /ExtGState /ca {alpha} /CA {alpha} >>")
    kind, resources = doc.xref_get_key(page.xref, "Resources")
    target, prefix = (int(resources.split()[0]), "") if kind == "xref" else (page.xref, "Resources/")
    doc.xref_set_key(target, prefix + "XObject", f"<< /Fm0 {form} 0 R >>")
    doc.xref_set_key(target, prefix + "ExtGState", f"<< /G0 {state} 0 R >>")
    contents = page.get_contents()[0]
    doc.update_stream(contents, doc.xref_stream(contents) + b"\nq /G0 gs /Fm0 Do Q\n")
    return _doc_bytes(doc)
