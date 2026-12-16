import hashlib
import os
import subprocess
import sys

import pymupdf
import pytest

from fixtures import empty_pdf, encrypted_pdf, form_pdf, images_pdf, raw_pdf, scan_pdf, text_pdf
from pdf_text import IMAGE_SHARE, INVISIBLE_SHARE, LOOK_SHARE, PdfError, _image_share, convert, render_page
from textcopy import parse, render


def _convert(pdf):
    return convert(pdf, "th-1", "x.pdf", "2026-12-15", "0.1.0")


def _states(c):
    return [p.state for p in c.text_copy.pages]


def test_text_pdf():
    pdf = text_pdf(["First page", "Second page"])
    c = convert(pdf, "th-91be07", "50-Contracts/x_th-91be07.pdf", "2026-12-15", "0.1.0")
    assert [p.state for p in c.text_copy.pages] == ["text", "text"] and c.look_at == []
    assert c.text_copy.pages[1].body == "Second page"
    assert c.sha256 == hashlib.sha256(pdf).hexdigest() and c.size == len(pdf) and c.text_copy.header["total_pages"] == "2"


def test_header():
    pdf = text_pdf(["a"])
    c = convert(pdf, "th-91be07", "50-Contracts/x_th-91be07.pdf", "2026-12-15", "0.1.0")
    assert c.text_copy.header == {
        "id": "th-91be07", "source": "50-Contracts/x_th-91be07.pdf",
        "source_sha256": hashlib.sha256(pdf).hexdigest(), "total_pages": "1",
        "text_status": "text-layer", "converter": "casa-archive 0.1.0 (PyMuPDF 1.28.2)", "made": "2026-12-15",
    }
    assert IMAGE_SHARE == 0.5


def test_scan_without_text_is_unreadable_and_worth_a_look():
    c = convert(scan_pdf(pages=2), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert [p.state for p in c.text_copy.pages] == ["unreadable"] * 2 and c.look_at == [1, 2]
    assert c.text_copy.header["text_status"] == "partial"


def test_scan_with_a_scanners_text_layer_is_marked_scan():
    c = convert(scan_pdf(pages=1, hidden_text="Aanslag 2025"), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert c.text_copy.pages[0].state == "scan" and "Aanslag 2025" in c.text_copy.pages[0].body and c.look_at == [1]


@pytest.mark.parametrize("boxes, state", [
    ([(0, 0, 1, 0.4), (0, 0, 1, 0.4)], "text"),     # the same 40% twice is 40%, not 80%
    ([(0, -0.6, 1, 0.4)], "text"),                   # only the 40% on the page counts
    ([(0, 0, 1, 0.3), (0, 0.25, 1, 0.55)], "scan"),   # overlapping: 55% together
    ([(0, 0, 0.5, 1), (0.5, 0, 1, 0.2)], "scan"),    # side by side: 60%
])
def test_image_share_is_the_union_on_the_page(boxes, state):
    c = convert(images_pdf(boxes), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert c.text_copy.pages[0].state == state and c.look_at == [1]   # 40% is worth a look too


# --- the state comes from what the text is ------------------------------------
# These pages are written by hand (fixtures.raw_pdf), not with PyMuPDF.

def _image(width, height):
    return f"q {width} 0 0 {height} 0 0 cm /I Do Q "


def _text(text, mode=0, y=100):
    """A line of text; mode is the PDF text render mode (0 visible, 3 invisible)."""
    return f"BT /F 12 Tf {mode} Tr 20 {y} Td ({text}) Tj ET "


@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
def test_a_rotated_scan_with_a_scanners_text_layer_is_a_scan(rotate):
    # A narrow page (a receipt) that is one image, with the scanner's invisible reading of it.
    c = _convert(raw_pdf([(300, 800, rotate, _image(300, 800) + _text("OCR1", mode=3))]))
    assert _states(c) == ["scan"] and c.look_at == [1] and c.text_copy.pages[0].body == "OCR1"
    assert c.text_copy.header["text_status"] == "scan"


@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
def test_the_image_share_does_not_depend_on_the_rotation(rotate):
    # Visible text over a full-page image: only the image share can call it a scan.
    c = _convert(raw_pdf([(300, 800, rotate, _image(300, 800) + _text("Stamped"))]))
    assert _states(c) == ["scan"] and c.look_at == [1]


@pytest.mark.parametrize("unit", [1, 4])
@pytest.mark.parametrize("crop", [False, True])
@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
def test_one_picture_covers_one_share_however_the_page_is_turned_cropped_or_scaled(rotate, crop, unit):
    # A strip along one edge, 30% of the page that shows. With crop the page
    # that shows starts 50 in from the corner of the sheet; with unit 4 every
    # length on the page counts four times (/UserUnit).
    off = 50 if crop else 0
    width, height = 1000 - 2 * off, 400 - 2 * off
    content = (f"q {width} 0 0 {0.3 * height} {off} {off} cm /I Do Q "
               f"BT /F 12 Tf {off + 20} {off + height - 40} Td (Sheet 01) Tj ET")
    entries = f"/UserUnit {unit} " + (f"/CropBox [{off} {off} {1000 - off} {400 - off}]" if crop else "")
    pdf = raw_pdf([(1000, 400, rotate, content)], page=entries)
    assert _image_share(pymupdf.open(stream=pdf, filetype="pdf")[0]) == pytest.approx(0.3)
    c = _convert(pdf)
    assert _states(c) == ["text"] and c.look_at == [1] and c.text_copy.pages[0].body == "Sheet 01"


@pytest.mark.parametrize("rotate", [0, 180, 90])
def test_a_scaled_large_format_scan_is_a_scan_at_every_rotation(rotate):
    # A drawing: one raster over the whole page, a sheet number in real text, /UserUnit 4.
    c = _convert(raw_pdf([(1000, 125, rotate, _image(1000, 125) + _text("Sheet 01"))], page="/UserUnit 4"))
    assert _states(c) == ["scan"] and c.look_at == [1]


def test_invisible_text_on_a_page_with_no_image_is_a_scan_to_look_at():
    c = _convert(raw_pdf([(300, 400, 0, _text("ghost", mode=3))]))
    assert _states(c) == ["scan"] and c.look_at == [1] and c.text_copy.header["text_status"] == "scan"


@pytest.mark.parametrize("hidden, shown, state", [(95, 5, "scan"), (90, 10, "scan"), (85, 15, "text")])
def test_nearly_all_of_the_text_has_to_be_invisible(hidden, shown, state):
    assert INVISIBLE_SHARE == 0.9
    page = _text("h" * hidden, mode=3, y=200) + _text("s" * shown, y=100)
    c = _convert(raw_pdf([(900, 400, 0, page)]))
    assert _states(c) == [state] and c.look_at == ([1] if state == "scan" else [])


@pytest.mark.parametrize("mode", [0, 1, 2], ids=["fill", "stroke", "fill-and-stroke"])
@pytest.mark.parametrize("hidden, shown, state", [("Invoice 1234567890", "12", "scan"), ("Invoice 123456789", "123", "text")])
def test_a_visible_glyph_counts_once_however_it_is_drawn(hidden, shown, state, mode):
    # 18 of 20 characters invisible is a scan, 17 of 20 is not. Text drawn with
    # fill and stroke comes twice in get_texttrace(); it is on the page once.
    assert (len(hidden), len(shown)) in ((18, 2), (17, 3))
    c = _convert(raw_pdf([(300, 800, 0, _text(hidden, mode=3) + _text(shown, mode=mode, y=150))]))
    assert _states(c) == [state] and c.look_at == ([1] if state == "scan" else [])


def test_a_page_drawn_with_fill_and_stroke_is_text():
    c = _convert(raw_pdf([(300, 800, 0, _text("Invoice 1234567890", mode=2))]))
    assert _states(c) == ["text"] and c.look_at == []


def test_one_invisible_word_on_a_page_of_real_text_changes_nothing():
    doc = pymupdf.open(); page = doc.new_page()
    page.insert_text((72, 100), "The parties agree as follows, and so on for a full line of text.")
    page.insert_text((72, 400), "DRAFT", render_mode=3)
    c = _convert(doc.tobytes())
    assert _states(c) == ["text"] and c.look_at == []


def test_an_empty_page_is_unreadable():
    c = _convert(raw_pdf([(300, 400, 0, "")]))
    assert _states(c) == ["unreadable"] and c.look_at == [1]


# --- the order of the text ----------------------------------------------------

_LINES = ["Alice owes Bob", "the sum of 100 euro", "payable in June"]


def _lines(matrix, x, y, dx, dy):
    """_LINES in that order in the content stream, written with the text matrix
    ``matrix`` (a b c d): the first line at x y, each next one dx dy further."""
    return "".join(f"BT /F 12 Tf {matrix} {x + i * dx} {y + i * dy} Tm ({line}) Tj ET "
                   for i, line in enumerate(_LINES))


def _body(pdf):
    c = _convert(pdf)
    assert _states(c) == ["text"]
    return c.text_copy.pages[0].body


@pytest.mark.parametrize("size, rotate, drawn", [
    ((600, 800), 180, ("-1 0 0 -1", 580, 100, 0, 20)),   # upside down: "Alice owes Bob" read "Bob owes Alice"
    ((800, 600), 90, ("0 1 -1 0", 100, 20, 20, 0)),      # sideways: the usual landscape page
    ((800, 600), 270, ("0 -1 1 0", 500, 780, -20, 0)),
])
def test_content_drawn_turned_and_shown_upright_by_rotate_reads_as_the_plain_page(size, rotate, drawn):
    width, height = size
    plain = raw_pdf([(width, height, 0, _lines("1 0 0 1", 20, height - 100, 0, -20))])
    turned = raw_pdf([(*(size if rotate == 180 else size[::-1]), rotate, _lines(*drawn))])
    assert render_page(turned, 1) == render_page(plain, 1)   # the same page to the eye
    assert _body(turned) == _body(plain) == "\n".join(_LINES)


def test_a_page_that_is_only_turned_keeps_its_words_in_order():
    # Normally drawn text with /Rotate 90: the page shows sideways, the text is as written.
    assert _body(raw_pdf([(600, 800, 90, _lines("1 0 0 1", 20, 700, 0, -20))])) == "\n".join(_LINES)


def test_an_unrotated_page_is_read_by_position_not_in_the_order_it_was_written():
    last, first, middle = (_text(line, y=y) for line, y in zip(_LINES[::-1], (660, 680, 700)))
    assert _body(raw_pdf([(600, 800, 0, last + first + middle)])) == "\n".join(_LINES)


# --- look_at is a wider hint than the state -----------------------------------

@pytest.mark.parametrize("share, looked", [(0.3, True), (0.12, True), (0.08, False)])
def test_a_page_with_a_sizeable_image_is_worth_a_look_and_stays_text(share, looked):
    assert LOOK_SHARE == 0.1
    c = _convert(images_pdf([(0, 0, 1, share)]))        # a pasted scan, or a logo
    assert _states(c) == ["text"] and c.look_at == ([1] if looked else [])


# A printed form: a question and two drawn boxes, no form field.
_PRINTED_FORM = (_text("Renew the lease?", y=700) + "BT /F 12 Tf 60 650 Td (Yes) Tj ET BT /F 12 Tf 160 650 Td (No) Tj ET "
                 "20 640 30 30 re S 120 640 30 30 re S ")
_HIGHLIGHT = ("<< /Type /Annot /Subtype /Highlight /Rect [20 696 120 712] /F 4 /C [1 1 0] "
              "/QuadPoints [20 712 120 712 20 696 120 696] >>")
_NOTE = "<< /Type /Annot /Subtype /FreeText /Rect [200 600 400 630] /F 4 /Contents (agreed, JB) /DA (/Helv 12 Tf 0 g) >>"
_LINK = ("<< /Type /Annot /Subtype /Link /Rect [20 696 120 712] /Border [0 0 0] "
         "/A << /S /URI /URI (https://example.org/) >> >>")


def _pen_cross(x):
    """A cross drawn with a viewer's pen in the box at x: an ink annotation."""
    return (f"<< /Type /Annot /Subtype /Ink /Rect [{x} 640 {x + 30} 670] /F 4 /C [0 0 1] /Border [0 0 2] "
            f"/InkList [[{x} 640 {x + 30} 670] [{x} 670 {x + 30} 640]] >>")


def test_a_pen_mark_on_a_printed_form_is_not_in_the_text_and_its_page_is_worth_a_look():
    unmarked, yes, no = (raw_pdf([(600, 800, 0, _PRINTED_FORM)], annot=mark) for mark in ("", _pen_cross(20), _pen_cross(120)))
    assert len({render_page(pdf, 1) for pdf in (unmarked, yes, no)}) == 3   # three different pages to the eye,
    copies = [_convert(pdf) for pdf in (unmarked, yes, no)]
    assert len({c.text_copy.pages[0].body for c in copies}) == 1            # one and the same text
    assert [c.look_at for c in copies] == [[], [1], [1]]
    assert all(_states(c) == ["text"] for c in copies)


@pytest.mark.parametrize("annot, looked", [(_HIGHLIGHT, True), (_NOTE, True), (_LINK, False)],
                         ids=["highlight", "note", "link"])
def test_a_page_with_any_annotation_is_worth_a_look_and_a_link_is_not_one(annot, looked):
    pdf = raw_pdf([(600, 800, 0, _PRINTED_FORM)], annot=annot)
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:                  # MuPDF reads the dictionary as that kind
        assert bool(doc[0].get_links()) is not looked
    c = _convert(pdf)
    assert _states(c) == ["text"] and c.look_at == ([1] if looked else [])


@pytest.mark.parametrize("rotate, looked", [(0, False), (90, True), (180, True), (270, True)])
def test_a_turned_page_with_text_is_worth_a_look_and_stays_text(rotate, looked):
    # Its text keeps the PDF's own order and has no layout, so a table on it can read wrongly.
    c = _convert(raw_pdf([(600, 800, rotate, _lines("1 0 0 1", 20, 700, 0, -20))]))
    assert _states(c) == ["text"] and c.look_at == ([1] if looked else [])


def test_a_turned_page_without_text_is_listed_for_its_state():
    c = _convert(raw_pdf([(600, 800, 90, "")]))
    assert _states(c) == ["unreadable"] and c.look_at == [1]


def _damaged_then_sound() -> bytes:
    """Two pages; the first one's content stream breaks half way."""
    broken = _text("kept", y=300) + "(( " + _text("lost", y=200)
    return raw_pdf([(300, 400, 0, broken), (300, 400, 0, _text("sound"))])


def test_a_page_mupdf_complained_about_is_worth_a_look():
    c = _convert(_damaged_then_sound())
    assert _states(c) == ["text", "text"] and c.look_at == [1]
    assert "kept" in c.text_copy.pages[0].body and "lost" not in c.text_copy.pages[0].body


def test_a_complaint_does_not_stick_to_the_next_document():
    _convert(_damaged_then_sound())
    assert _convert(text_pdf(["a", "b"])).look_at == []


def test_a_complaint_about_the_file_is_not_pinned_on_its_first_page():
    # A wrong cross-reference offset: MuPDF repairs the file when it opens it,
    # and says so before any page is read. The pages themselves are sound.
    pdf = raw_pdf([(300, 400, 0, _text("one")), (300, 400, 0, _text("two"))])
    at = pdf.rindex(b"startxref\n") + len(b"startxref\n")
    pdf = pdf[:at] + b"7" + pdf[at:]
    c = _convert(pdf)
    assert _states(c) == ["text", "text"] and c.look_at == []


@pytest.mark.parametrize("times", [1, 2, 3])
def test_a_warning_the_trace_raises_is_not_a_complaint_about_any_page(monkeypatch, times):
    # On a sound pdfTeX file get_texttrace() warns about a font's glyphs where
    # reading the text and the images did not. The converter calls the trace
    # for its own purpose, so what the trace says is not about the page. MuPDF
    # holds a repeated warning back and hands it over at the next read: that
    # must not land on the next page, or on the next document.
    trace = pymupdf.Page.get_texttrace

    def noisy(page):
        for _ in range(times):
            pymupdf.mupdf.fz_warn("FT_Get_Advance(CMR6,3): invalid glyph index")
        return trace(page)

    with monkeypatch.context() as patched:
        patched.setattr(pymupdf.Page, "get_texttrace", noisy)
        c = _convert(text_pdf(["one", "two", "three"]))
        assert _states(c) == ["text"] * 3 and c.look_at == []
        assert pymupdf.TOOLS.mupdf_warnings() == ""             # nothing waits in MuPDF once a document is done
        assert _convert(_damaged_then_sound()).look_at == [1]   # a complaint from reading the page still counts
        _convert(text_pdf(["one"]))
    assert _convert(text_pdf(["the next document"])).look_at == []


def test_form_values_reach_the_text():
    c = convert(form_pdf({"naam": "Test Holding B.V."}), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert "- naam: Test Holding B.V." in c.text_copy.pages[0].body and c.look_at == [1]


def test_an_empty_form_field_is_left_out_of_the_text_and_its_page_is_still_worth_a_look():
    c = convert(form_pdf({"naam": ""}), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert "Form fields:" not in c.text_copy.pages[0].body and c.look_at == [1]


_LIST_BOX = ("<< /Type /Annot /Subtype /Widget /FT /Ch /Ff 2097152 /Rect [20 200 200 260] /T (Selection) "
             "/Opt [(One)(Two)(Three)] /V [{chosen}] /I [{at}] /DA (/F 12 Tf 0 g) >>")


@pytest.mark.parametrize("chosen, at", [("(One)(Three)", "0 2"), ("(Two)(Three)", "1 2")])
def test_a_page_with_a_form_field_is_worth_a_look_whatever_its_value_reads_as(chosen, at):
    # A list box with two options chosen: PyMuPDF gives its value as "", so the
    # text cannot say what was chosen. The page is listed, and the image shows it.
    c = _convert(raw_pdf([(300, 400, 0, _text("Approved suppliers"))], widget=_LIST_BOX.format(chosen=chosen, at=at)))
    assert _states(c) == ["text"] and c.look_at == [1]


def test_a_box_that_is_not_ticked_is_left_out_and_a_ticked_one_is_listed():
    c = _convert(form_pdf({"akkoord": False}))
    assert "Form fields:" not in c.text_copy.pages[0].body and c.look_at == [1]
    c = _convert(form_pdf({"akkoord": True}))
    assert "- akkoord: Yes" in c.text_copy.pages[0].body and c.look_at == [1]


_FIELD = "<< /Type /Annot /Subtype /Widget /FT /{kind} /Rect [20 200 200 230] /T (Power) /V ({value}) /DA (/F 12 Tf 0 g) >>"


@pytest.mark.parametrize("build", [
    lambda: form_pdf({"Power": "Off"}),
    lambda: raw_pdf([(300, 400, 0, _text("Switch"))], widget=_FIELD.format(kind="Tx", value="Off")),
], ids=["made-with-pymupdf", "written-by-hand"])
def test_a_text_field_that_says_off_is_listed(build):
    c = _convert(build())
    assert "- Power: Off" in c.text_copy.pages[0].body and c.look_at == [1]


def test_a_hand_written_box_that_is_off_is_left_out():
    c = _convert(raw_pdf([(300, 400, 0, _text("Switch"))], widget=_FIELD.format(kind="Btn", value="Off")))
    assert "Form fields:" not in c.text_copy.pages[0].body and c.look_at == [1]


@pytest.mark.parametrize("rule", [
    "<< /S /r >>", "<< /S /A /St 28 >>", "<< /P (A/B-) /S /D >>", "<< /S /D /St 5 0 R >>",
], ids=["roman", "letters-past-z", "prefix", "indirect-start"])
def test_a_pdf_with_page_labels_converts_and_carries_none(rule):
    # v1 writes no printed page label: PyMuPDF's labels cannot be trusted, and
    # the page number is the citation.
    pdf = raw_pdf([(300, 400, 0, _text(f"Page {n}")) for n in (1, 2)],
                  catalog=f"/PageLabels << /Nums [0 {rule}] >>")
    # Object 5 is spare in a hand-written PDF with no form field: it becomes
    # the number the last rule points at (same length, so the offsets hold).
    assert pdf.count(b"5 0 obj\nnull\n") == 1
    c = _convert(pdf.replace(b"5 0 obj\nnull\n", b"5 0 obj\n15  \n"))
    assert [p.printed for p in c.text_copy.pages] == [None, None] and c.look_at == []
    assert "\n[p.1]\n" in render(c.text_copy) and "printed" not in render(c.text_copy)


def test_two_hundred_pages():
    c = convert(text_pdf([f"Page {n}" for n in range(1, 201)]), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert len(parse(render(c.text_copy)).pages) == 200


@pytest.mark.parametrize("data, code", [(b"hello", "not_a_pdf"), (b"%PDF-1.7\n", "not_a_pdf"), (b"", "not_a_pdf")])
def test_files_that_are_not_pdfs(data, code):                   # Review Focus 3
    with pytest.raises(PdfError) as e: convert(data, "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert e.value.code == code and "\n" not in str(e.value)


def test_password_protected_pdf():                              # Review Focus 3
    with pytest.raises(PdfError) as e: convert(encrypted_pdf(), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert e.value.code == "needs_password" and "\n" not in str(e.value)


def test_pdf_without_pages():
    with pytest.raises(PdfError) as e: convert(empty_pdf(), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert e.value.code == "no_pages"
    with pytest.raises(PdfError) as e: render_page(empty_pdf(), 1)
    assert e.value.code == "no_pages"


def test_render_page():
    png = render_page(scan_pdf(pages=1), 1)
    assert png.startswith(b"\x89PNG") and max(pymupdf.Pixmap(png).width, pymupdf.Pixmap(png).height) <= 2000
    with pytest.raises(PdfError): render_page(text_pdf(["a"]), 2)


def test_render_page_at_150_dpi():
    pix = pymupdf.Pixmap(render_page(text_pdf(["a"]), 1))   # A4: 595.3 x 841.9 pt
    assert (pix.width, pix.height) == (1241, 1754)


def test_render_page_scales_a_large_page_down():
    doc = pymupdf.open(); doc.new_page(width=2384, height=3370)  # A0
    pix = pymupdf.Pixmap(render_page(doc.tobytes(), 1))
    assert max(pix.width, pix.height) == 2000 and pix.width > 1400


@pytest.mark.parametrize("page", [0, -1, 7])
def test_render_page_that_does_not_exist(page):
    with pytest.raises(PdfError) as e: render_page(text_pdf(["a", "b", "c"]), page)
    assert e.value.code == "no_such_page" and str(e.value) == f"This PDF has 3 pages; there is no page {page}."


def test_render_errors():
    with pytest.raises(PdfError) as e: render_page(b"hello", 1)
    assert e.value.code == "not_a_pdf"
    with pytest.raises(PdfError) as e: render_page(encrypted_pdf(), 1)
    assert e.value.code == "needs_password"


_QUIET_CHECK = """
import sys
from pdf_text import PdfError, convert, render_page
pdf = sys.stdin.buffer.read()
convert(pdf, "th-1", "x.pdf", "2026-12-15", "0.1.0")
render_page(pdf, 1)
for data in (b"hello", b""):
    try:
        convert(data, "th-1", "x.pdf", "2026-12-15", "0.1.0")
    except PdfError:
        pass
"""


def test_mupdf_diagnostics_stay_quiet():
    # MuPDF reports problems through pymupdf.message(), which writes to stdout:
    # in a stdio MCP server that would corrupt the protocol stream. Run in a
    # fresh process, as the server does (pytest's own capture hides it here).
    doc = pymupdf.open(); page = doc.new_page(); page.insert_text((72, 72), "x")
    doc.update_stream(page.get_contents()[0], b"q 100 0 0 100 0 0 cm /NoSuchImage Do Q BT (x Tj ET ]]")
    server = os.path.join(os.path.dirname(__file__), "..", "server")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([server, os.path.join(server, "vendor")])}
    run = subprocess.run([sys.executable, "-c", _QUIET_CHECK], input=doc.tobytes(), capture_output=True, env=env)
    assert (run.returncode, run.stdout, run.stderr) == (0, b"", b"")
