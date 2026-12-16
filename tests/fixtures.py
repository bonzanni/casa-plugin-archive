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


def images_pdf(boxes: list[tuple[float, float, float, float]], rotate: int = 0,
               crop: bool = False) -> bytes:
    """One page with a line of visible text and one image per box.

    Boxes are fractions of the page (x0, y0, x1, y1) and may reach past its edge.
    ``rotate`` turns the finished page (its /Rotate entry). With ``crop`` the
    visible page starts 50 pt in from the corner of a larger sheet.
    """
    doc = pymupdf.open()
    off = 50 if crop else 0
    page = doc.new_page(width=_W + 2 * off, height=_H + 2 * off)
    pix = _grey_pixmap()
    for x0, y0, x1, y1 in boxes:
        page.insert_image(pymupdf.Rect(off + x0 * _W, off + y0 * _H, off + x1 * _W, off + y1 * _H),
                          pixmap=pix, keep_proportion=False)
    page.insert_text((off + 72, off + _H * 0.7), "Aanslag 2025")
    if crop:
        page.set_cropbox(pymupdf.Rect(off, off, off + _W, off + _H))
    page.set_rotation(rotate)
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


def _with_labels(labels: list[dict], pages: int) -> bytes:
    doc = pymupdf.open()
    for n in range(1, pages + 1):
        doc.new_page(width=_W, height=_H).insert_text((72, 100), f"Page {n}")
    doc.set_page_labels(labels)
    return _doc_bytes(doc)


def labelled_pdf() -> bytes:
    """Three pages printed as i, ii, 1."""
    return _with_labels([{"startpage": 0, "prefix": "", "style": "r", "firstpagenum": 1},
                         {"startpage": 2, "prefix": "", "style": "D", "firstpagenum": 1}], 3)


def odd_labelled_pdf() -> bytes:
    """Seven pages printed as "a|b", " ", "3", " iv ", "x]y", "c<newline>d", "e\\f".

    The /PageLabels tree is written by hand with hex strings, so each label
    holds exactly these characters (``set_page_labels`` would escape some).
    """
    doc = pymupdf.open()
    for n in range(1, 8):
        doc.new_page(width=_W, height=_H).insert_text((72, 100), f"Page {n}")
    prefixes = {0: "a|b", 1: " ", 3: " iv ", 4: "x]y", 5: "c\nd", 6: "e\\f"}
    nums = []
    for n in range(7):
        if n == 2:  # printed "3", the same as its page number
            nums.append("2<</S/D/St 3>>")
        else:
            nums.append(f"{n}<</P<{prefixes[n].encode().hex()}>>>")
    doc.xref_set_key(doc.pdf_catalog(), "PageLabels", f"<</Nums[{' '.join(nums)}]>>")
    return _doc_bytes(doc)


def raw_pdf(pages: list[tuple[int, int, int, str]], catalog: str = "", widget: str = "") -> bytes:
    """A PDF written by hand, object by object: no PyMuPDF call builds it, so it
    does not share a blind spot with the converter.

    Each page is (width, height, rotate, content stream). A content stream may
    use the font ``/F`` (Helvetica) and the image ``/I`` (2 x 2 grey pixels,
    drawn into the unit square). ``catalog`` is extra catalog entries, such as
    ``/PageLabels``; ``widget`` is one form-field dictionary, put on every page.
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
        widget or "null",
    ]
    for i, (width, height, rotate, content) in enumerate(pages):
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Rotate {rotate} "
                       f"/Resources << /Font << /F 3 0 R >> /XObject << /I 4 0 R >> >> "
                       f"/Contents {7 + 2 * i} 0 R{' /Annots [5 0 R]' if widget else ''} >>")
        objects.append(stream(content))
    out, offsets = "%PDF-1.7\n", []
    for n, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n"
    out += (f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
            + "".join(f"{o:010} 00000 n \n" for o in offsets)
            + f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF\n")
    return out.encode("ascii")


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
