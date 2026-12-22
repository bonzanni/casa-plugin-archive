import hashlib
import math
import os
import subprocess
import sys

import pymupdf
import pytest

import fixtures
import pdf_text
from fixtures import empty_pdf, encrypted_pdf, form_pdf, images_pdf, raw_pdf, scan_pdf, text_pdf
from pdf_text import FEW_CHARS, IMAGE_SHARE, LOOK_SHARE, UNDER_SHARE, PdfError, _image_share, convert, render_page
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


def test_a_scan_with_a_scanners_text_layer_keeps_none_of_it():
    c = convert(scan_pdf(pages=1, hidden_text="Aanslag 2025"), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == "" and c.look_at == [1]
    assert "Aanslag" not in render(c.text_copy)


def test_convert_never_gives_scan():
    # Only an agent that read the page from its image writes "scan" (set_page_text).
    pdfs = [scan_pdf(pages=1, hidden_text="Aanslag 2025"), fixtures.under_picture_pdf(), fixtures.mostly_picture_pdf(),
            fixtures.part_scan_pdf(), fixtures.statement_pdf(), images_pdf([(0, 0, 1, 1)])]
    assert all("scan" not in _states(_convert(pdf)) for pdf in pdfs)
    assert all(_convert(pdf).text_copy.header["text_status"] != "scan" for pdf in pdfs)


@pytest.mark.parametrize("boxes, state", [
    ([(0, 0, 1, 0.4), (0, 0, 1, 0.4)], "text"),     # the same 40% twice is 40%, not 80%
    ([(0, -0.6, 1, 0.4)], "text"),                   # only the 40% on the page counts
    ([(0, 0, 1, 0.3), (0, 0.25, 1, 0.55)], "unreadable"),   # overlapping: 55% together
    ([(0, 0, 0.5, 1), (0.5, 0, 1, 0.2)], "unreadable"),    # side by side: 60%
])
def test_image_share_is_the_union_on_the_page(boxes, state):
    # Mostly an image with a dozen characters of its own: not read yet, and its own words are kept.
    c = convert(images_pdf(boxes), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert _states(c) == [state] and c.text_copy.pages[0].body == "Aanslag 2025" and c.look_at == [1]  # 40% is worth a look too


# --- the state comes from what the text is ------------------------------------
# These pages are written by hand (fixtures.raw_pdf), not with PyMuPDF.

def _image(width, height):
    return f"q {width} 0 0 {height} 0 0 cm /I Do Q "


def _text(text, mode=0, y=100):
    """A line of text; mode is the PDF text render mode (0 visible, 3 invisible)."""
    return f"BT /F 12 Tf {mode} Tr 20 {y} Td ({text}) Tj ET "


@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
def test_a_rotated_scan_with_a_scanners_text_layer_keeps_none_of_it(rotate):
    # A narrow page (a receipt) that is one image, with the scanner's invisible reading of it.
    c = _convert(raw_pdf([(300, 800, rotate, _image(300, 800) + _text("OCR1", mode=3))]))
    assert _states(c) == ["unreadable"] and c.look_at == [1] and c.text_copy.pages[0].body == ""
    assert c.text_copy.header["text_status"] == "partial"


@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
def test_the_image_share_does_not_depend_on_the_rotation(rotate):
    # Visible text over a full-page image: only the image share makes it a page not read yet.
    c = _convert(raw_pdf([(300, 800, rotate, _image(300, 800) + _text("Stamped"))]))
    assert _states(c) == ["unreadable"] and c.look_at == [1] and c.text_copy.pages[0].body == "Stamped"


def _unit_pdf(unit, stored="0"):
    content = _text("Visible line", y=340) + _text("Second line", y=320)
    pdf = raw_pdf([(400, 400, 0, content)], page=f"/UserUnit {unit}" if unit not in ("", "indirect") else "")
    if unit != "indirect":
        return pdf
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        number = doc.get_new_xref()
        doc.update_object(number, stored)
        doc.xref_set_key(doc.page_xref(0), "UserUnit", f"{number} 0 R")
        return doc.tobytes()


@pytest.mark.parametrize("unit", ["0", "0.0", "-1", "-0.5", "indirect"])
def test_a_nonpositive_unit_reads_as_one(unit):
    pdf = _unit_pdf(unit)
    c = _convert(pdf)
    assert _states(c) == ["text"] and c.look_at == []
    assert c.text_copy.pages[0].body == _body(_unit_pdf("1")) == "Visible line\nSecond line"
    assert c.text_copy.header["source_sha256"] == hashlib.sha256(pdf).hexdigest()


def _pixels(pdf, part=None):
    pix = pymupdf.Pixmap(render_page(pdf, 1, part=part)[0])
    return pix.width, pix.height, pix.samples


@pytest.mark.parametrize("unit", ["0", "-1", "indirect"])
@pytest.mark.parametrize("part", [None, "top"])
def test_a_nonpositive_unit_draws_as_one(unit, part):
    assert _pixels(_unit_pdf(unit), part) == _pixels(_unit_pdf("1"), part)


@pytest.mark.parametrize("unit, side", [("2.5", 1932), ("4", 1932), ("", 1112), ("(bad)", 1112)])
def test_other_units_keep_their_text_and_size(unit, side):
    pdf = _unit_pdf(unit)
    assert _body(pdf) == "Visible line\nSecond line"
    assert _pixels(pdf)[:2] == (side, side)


def _unit_after_page(pdf):
    """The page's /UserUnit before and after ``_page``; for a reference, with the object it points at."""
    def stored(doc):
        kind, value = found = doc.xref_get_key(doc.page_xref(0), "UserUnit")
        number = int(value.split()[0]) if kind == "xref" else 0
        return found + ((doc.xref_object(number, compressed=True),) if 0 < number < doc.xref_length() else ())

    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        before = stored(doc)
        pdf_text._page(doc, 0)
        return before, stored(doc)


def test_a_unit_stored_apart_that_is_no_number_is_left_alone():
    pdf = _unit_pdf("indirect", "(bad)")
    assert _body(pdf) == "Visible line\nSecond line"
    assert _pixels(pdf)[:2] == (1112, 1112)
    before, after = _unit_after_page(pdf)
    assert after == before and before[0] == "xref" and before[2] == "(bad)"


@pytest.mark.parametrize("target", ["999 0 R", "0 0 R"])
def test_a_unit_that_points_at_no_object_is_left_alone(target):
    with pymupdf.open(stream=_unit_pdf(""), filetype="pdf") as doc:
        doc.xref_set_key(doc.page_xref(0), "UserUnit", target)
        pdf = doc.tobytes()
    assert _body(pdf) == "Visible line\nSecond line"
    assert _pixels(pdf)[:2] == (1112, 1112)
    assert _unit_after_page(pdf) == (("xref", target), ("xref", target))


def test_a_unit_written_as_text_is_not_rewritten():
    assert _unit_after_page(_unit_pdf("(0)")) == (("string", "0"), ("string", "0"))


def test_a_page_without_text_is_not_searched_for_a_stencil(monkeypatch):
    monkeypatch.setattr(pdf_text, "_stencil", lambda page: pytest.fail("looked for a stencil on a page with no text"))
    c = _convert(raw_pdf([(400, 400, 0, "")]))
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == ""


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
def test_a_scaled_large_format_scan_is_not_read_yet_at_every_rotation(rotate):
    # A drawing: one raster over the whole page, a sheet number in real text, /UserUnit 4.
    c = _convert(raw_pdf([(1000, 125, rotate, _image(1000, 125) + _text("Sheet 01"))], page="/UserUnit 4"))
    assert _states(c) == ["unreadable"] and c.look_at == [1] and c.text_copy.pages[0].body == "Sheet 01"


def test_invisible_text_on_a_page_with_no_image_is_refused():
    c = _convert(raw_pdf([(300, 400, 0, _text("ghost", mode=3))]))
    assert _states(c) == ["unreadable"] and c.look_at == [1] and c.text_copy.pages[0].body == ""


@pytest.mark.parametrize("hidden, shown", [(95, 5), (50, 50), (1, 99)])
def test_any_hidden_glyph_refuses_the_whole_page(hidden, shown):
    page = _text("h" * hidden, mode=3, y=200) + _text("s" * shown, y=100)
    c = _convert(raw_pdf([(900, 400, 0, page)]))
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == "" and c.look_at == [1]


@pytest.mark.parametrize("mode", [0, 1, 2], ids=["fill", "stroke", "fill-and-stroke"])
def test_an_invisible_glyph_refuses_the_page_also_where_the_same_text_is_drawn_visibly(mode):
    # Invisible glyphs are not matched against visible ones: two fonts can give two different
    # characters one glyph number at one place. No page of the archives measured draws text both ways.
    c = _convert(raw_pdf([(300, 800, 0, _text("Invoice 1234567890", mode=3) + _text("Invoice 1234567890", mode=mode))]))
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == ""


def test_an_invisible_character_of_another_font_at_the_place_of_a_visible_one_refuses_the_page():
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=200)
    page.insert_text((20, 60), "Total:")
    page.insert_text((70, 60), "\u00a3", fontname="helv")
    page.insert_text((70, 60), "\u00a1", fontname="symb", render_mode=3)
    page.insert_text((90, 60), "500")
    c = _convert(fixtures._doc_bytes(doc))
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == ""


def test_the_pages_glyphs_are_those_that_reach_into_it_from_any_side():
    # Counted directly: a first letter whose origin is left of the page, or under it, still reaches in.
    for content, glyphs in ((fixtures.line("Total 900", 50, x=-3, size=12), 8), (fixtures.line("Total 900", -3, size=12), 8),
                            (fixtures.line("Total 900", 50, x=-300, size=12), 0), (fixtures.line("Total 900", 50), 8)):
        doc = pymupdf.open(stream=raw_pdf([(200, 100, 0, content)]), filetype="pdf")
        assert pdf_text._glyphs(doc[0]) == (glyphs, 0, 0), content


def test_a_page_drawn_with_fill_and_stroke_is_text():
    c = _convert(raw_pdf([(300, 800, 0, _text("Invoice 1234567890", mode=2))]))
    assert _states(c) == ["text"] and c.look_at == []


def test_a_signing_tools_hidden_placeholder_refuses_a_page_of_real_text():
    c = _convert(fixtures.signing_placeholder_pdf())
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == "" and c.look_at == [1]
    doc = pymupdf.open(); page = doc.new_page()
    page.insert_text((72, 100), "The parties agree as follows, and so on for a full line of text.")
    page.insert_text((72, 400), "DRAFT", render_mode=3)
    c = _convert(doc.tobytes())
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == ""


def test_a_page_that_is_part_text_and_part_scan_with_a_hidden_layer_is_refused():
    c = _convert(fixtures.part_scan_pdf())
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == "" and c.look_at == [1]


# --- text under a picture drawn after it --------------------------------------

def _glyphs(pdf):
    """(distinct glyphs, entries in the trace) of the first page."""
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        trace = doc[0].get_texttrace()
    return len({(g, o) for s in trace for _, g, o, _ in s["chars"]}), sum(len(s["chars"]) for s in trace)


@pytest.mark.parametrize("pdf", [
    fixtures.under_picture_pdf(),
    fixtures.under_picture_pdf(strips=8),
    fixtures.under_picture_pdf(stencil=True),
    fixtures.under_picture_pdf(strips=8, stencil=True),
    fixtures.under_picture_pdf(extras=True),
], ids=["one-picture", "eight-strips", "stencil", "stencil-strips", "space-and-corner-glyph"])
def test_text_drawn_first_under_a_full_page_picture_is_refused(pdf):
    c = _convert(pdf)
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == "" and c.look_at == [1]
    assert len(parse(render(c.text_copy)).pages[0].body) == 0


def test_the_picture_drawn_is_logged_as_the_kind_the_test_means():
    kinds = lambda pdf: {kind for kind, _ in pymupdf.open(stream=pdf, filetype="pdf")[0].get_bboxlog()}
    assert "fill-imgmask" in kinds(fixtures.under_picture_pdf(stencil=True))
    assert "fill-image" not in kinds(fixtures.under_picture_pdf(stencil=True))
    assert "fill-image" in kinds(fixtures.under_picture_pdf())


def test_a_stamp_in_fill_and_stroke_counts_each_glyph_once():
    # 174 of 290 glyphs are under the picture (60 %); counted by trace entry it would be 174 of 406 (43 %).
    pdf = fixtures.stamped_under_picture_pdf()
    assert _glyphs(pdf) == (290, 406) and 174 / 290 >= UNDER_SHARE > 174 / 406
    c = _convert(pdf)
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == ""


@pytest.mark.parametrize("under, state", [(3, "unreadable"), (2, "text")])
def test_half_of_the_glyphs_under_a_later_picture_refuses_the_page(under, state):
    # Lines of 58 glyphs: 3 of 6 under the picture is half, 2 of 6 is a third.
    # The picture covers the lower part of the page only, so the image share stays under half.
    content = fixtures.clauses(6 - under, top=760) + fixtures.clauses(under, top=200, first=20) + fixtures.picture(0, 0, 600, 240)
    c = _convert(raw_pdf([(600, 800, 0, content)]))
    assert _states(c) == [state] and (c.text_copy.pages[0].body == "") is (state == "unreadable")


def test_text_drawn_after_a_picture_is_not_under_it():
    # The same lines, the picture first: nothing is under a later picture.
    content = fixtures.picture(0, 0, 600, 240) + fixtures.clauses(3, top=760) + fixtures.clauses(3, top=200, first=20)
    c = _convert(raw_pdf([(600, 800, 0, content)]))
    assert _states(c) == ["text"] and "20 The parties" in c.text_copy.pages[0].body


@pytest.mark.parametrize("unit", [1, 4])
@pytest.mark.parametrize("crop", [False, True])
@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
def test_under_a_picture_is_measured_in_one_frame_however_the_page_is_turned_cropped_or_scaled(rotate, crop, unit):
    # The trace and the drawing log both give positions in the unrotated page,
    # shifted by the CropBox: a picture over the lower part refuses its lines and only those.
    entries = f"/UserUnit {unit} " + ("/CropBox [40 30 580 790]" if crop else "")
    covered = fixtures.clauses(3, top=760) + fixtures.clauses(3, top=200, first=20) + fixtures.picture(0, 0, 600, 240)
    beside = fixtures.clauses(4, top=760) + fixtures.clauses(2, top=200, first=20) + fixtures.picture(0, 0, 600, 240)
    assert _states(_convert(raw_pdf([(600, 800, rotate, covered)], page=entries))) == ["unreadable"]
    assert _states(_convert(raw_pdf([(600, 800, rotate, beside)], page=entries))) == ["text"]
    whole = _convert(fixtures.under_picture_pdf(rotate=rotate, page=entries))
    assert _states(whole) == ["unreadable"] and whole.text_copy.pages[0].body == ""


# --- a page that is mostly an image -------------------------------------------

def test_a_statement_on_a_background_picture_stays_text():
    c = _convert(fixtures.statement_pdf())
    body = c.text_copy.pages[0].body
    assert _states(c) == ["text"] and len(body) >= FEW_CHARS and body.startswith("00 The parties") and c.look_at == [1]


def test_a_mostly_image_page_with_one_short_line_is_not_read_yet_and_keeps_its_line():
    c = _convert(fixtures.mostly_picture_pdf())
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == "Page 1 of 3" and c.look_at == [1]


@pytest.mark.parametrize("lines, state", [(3, "unreadable"), (4, "text")])
def test_two_hundred_characters_on_a_mostly_image_page_make_it_text(lines, state):
    # Three lines of 58 characters are 176 with their line breaks; four are 235.
    assert FEW_CHARS == 200
    c = _convert(raw_pdf([(600, 800, 0, fixtures.full_picture() + fixtures.clauses(lines))]))
    assert _states(c) == [state] and c.text_copy.pages[0].body.startswith("00 The parties")


def test_the_characters_are_counted_without_the_spaces_the_layout_adds():
    # The body keeps the layout (596 characters); what the page holds is 125.
    c = _convert(fixtures.spread_words_pdf())
    body = c.text_copy.pages[0].body
    assert _states(c) == ["unreadable"] and len(body) > FEW_CHARS and body.startswith("Total 1234   ")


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
    assert _alike(render_page(turned, 1), render_page(plain, 1))   # the same page to the eye
    assert _body(turned) == _body(plain) == "\n".join(_LINES)


def _alike(one, other) -> bool:
    """Two renderings of one page: same size, at most a tenth of a percent of
    their samples apart (glyphs drawn upside down are smoothed a little differently)."""
    a, b = pymupdf.Pixmap(one[0]), pymupdf.Pixmap(other[0])
    if (a.width, a.height, one[1]) != (b.width, b.height, other[1]):
        return False
    samples = bytes(a.samples)
    return sum(x != y for x, y in zip(samples, bytes(b.samples))) <= len(samples) / 1000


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
    assert c.small_images == ([] if looked else [1])


# --- why a page is on look_at, and the pages with only small images ----------

_REASONS = [
    "not read yet: read it from the image",
    "an image is drawn over part of the text: go by the image",
    "the text reads oddly",
    "an image over part of the page may hold words the text lacks",
    "form fields: a choice may show only on the page",
    "a mark or note was added to the page",
    "stored rotated: a table may read out of order",
    "the PDF library could not read it cleanly",
    "text is used as a stencil: check which words show",
]


def _why(c):
    return {w["reason"]: w["pages"] for w in c.why}


def test_the_reasons_are_nine_fixed_sentences_in_a_fixed_order():
    assert list(pdf_text.REASONS) == _REASONS


def test_a_stencil_beside_visible_text_keeps_both_lines():
    assert pdf_text._CLIPPED == pymupdf.mupdf.FZ_STEXT_CLIPPED
    content = _text("Visible line", y=340) + _text("Clip only 9000", mode=7, y=300)
    c = _convert(raw_pdf([(400, 400, 0, content)]))
    assert _states(c) == ["text"] and c.text_copy.pages[0].body == "Visible line\n\nClip only 9000"
    assert c.look_at == [1] and _why(c) == {_REASONS[8]: [1]}


def test_a_picture_painted_through_a_word_is_worth_a_look():
    line = _text("Visible line", y=340)
    picture = fixtures.picture(10, 290, 90, 320)
    pdf = raw_pdf([(400, 400, 0, line + _text("PAID", mode=7, y=300) + picture)])
    c = _convert(pdf)
    assert _states(c) == ["text"] and c.text_copy.pages[0].body == "Visible line\n\nPAID"
    assert c.look_at == [1] and _why(c) == {_REASONS[8]: [1]}
    painted = _pixels(pdf)
    assert painted != _pixels(raw_pdf([(400, 400, 0, line)]))
    assert painted != _pixels(raw_pdf([(400, 400, 0, line + picture)]))


def test_a_stencil_and_a_later_full_page_picture_still_refuse_the_text():
    content = _text("Visible line", y=340) + _text("PAID", mode=7) + _image(400, 400)
    c = _convert(raw_pdf([(400, 400, 0, content)]))
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == ""
    assert _why(c) == {_REASONS[0]: [1], _REASONS[3]: [1]}


@pytest.mark.parametrize("mode", [4, 5, 6])
def test_a_word_painted_and_used_as_a_stencil_is_listed_and_kept_twice(mode):
    c = _convert(raw_pdf([(400, 400, 0, _text("PAID", mode=mode))]))
    assert _states(c) == ["text"] and c.text_copy.pages[0].body == "PAIDPAID"
    assert c.look_at == [1] and _why(c) == {_REASONS[8]: [1]}


@pytest.mark.parametrize("mode", [0, 1, 2])
def test_a_word_only_painted_is_not_listed(mode):
    c = _convert(raw_pdf([(400, 400, 0, _text("PAID", mode=mode))]))
    assert _states(c) == ["text"] and c.text_copy.pages[0].body == "PAID" and c.look_at == []


@pytest.mark.parametrize("extra", ["", _text("PAID", mode=7)], ids=["alone", "with-stencil"])
def test_invisible_text_with_or_without_a_stencil_is_only_refused(extra):
    c = _convert(raw_pdf([(400, 400, 0, _text("Hidden", mode=3, y=300) + extra)]))
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == ""
    assert _why(c) == {_REASONS[0]: [1]}


def test_a_space_used_as_a_stencil_is_not_listed():
    # Only the space is on the page; the X is beyond its right edge.
    content = _text("Visible line", y=340) + "BT /F 12 Tf 7 Tr 40 300 Td ( ) Tj 500 0 Td (X) Tj ET"
    c = _convert(raw_pdf([(400, 400, 0, content)]))
    assert _states(c) == ["text"] and c.text_copy.pages[0].body == "Visible line" and c.look_at == []


def test_a_half_transparent_watermark_is_not_listed():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((40, 120), "DRAFT", fill_opacity=0.5)
    c = _convert(fixtures._doc_bytes(doc))
    assert _states(c) == ["text"] and c.text_copy.pages[0].body == "DRAFT" and c.look_at == []


def test_a_spaced_heading_initials_and_list_letters_keep_their_spaces():
    heading = "q BT /F 12 Tf 4 Tc 6 Tw 20 340 Td (SHARE PURCHASE AGREEMENT) Tj ET Q "
    content = heading + _text("J R R Tolkien", y=320) + _text("a b c", y=300)
    c = _convert(raw_pdf([(400, 400, 0, content)]))
    assert _states(c) == ["text"] and c.look_at == []
    assert c.text_copy.pages[0].body == "S H A R E  P U R C H A S E  A G R E E M E N T\nJ R R Tolkien\na b c"


def test_each_page_is_listed_under_every_reason_that_applies_in_the_fixed_order():
    glued = "".join(fixtures.line("x" * 60, 700 - 14 * n, size=6) for n in range(4))   # 243 characters, 3 line breaks
    pdf = raw_pdf([
        (600, 800, 0, fixtures.full_picture()),                                         # 1: an image and nothing else
        (600, 800, 0, fixtures.clauses(4) + fixtures.clauses(2, top=200, first=20)
         + fixtures.picture(0, 0, 600, 240)),                                           # 2: a third of its glyphs under a picture
        (600, 800, 0, glued),                                                           # 3: no word breaks
        (600, 800, 0, fixtures.clauses(5)),                                             # 4: plain text
        (600, 800, 90, fixtures.clauses(5) + fixtures.picture(500, 700, 540, 740)),     # 5: rotated, with a small picture
        (600, 800, 0, fixtures.clauses(5) + fixtures.picture(500, 700, 580, 780)),      # 6: plain text and a logo
    ])
    c = _convert(pdf)
    assert _states(c) == ["unreadable", "text", "text", "text", "text", "text"]
    assert c.why == [{"reason": _REASONS[0], "pages": [1]}, {"reason": _REASONS[1], "pages": [2]},
                     {"reason": _REASONS[2], "pages": [3]}, {"reason": _REASONS[3], "pages": [1, 2]},
                     {"reason": _REASONS[6], "pages": [5]}]
    assert c.look_at == [1, 2, 3, 5] and c.small_images == [6]
    assert c.text_copy.pages[2].body.split() == ["x" * 60] * 4             # the body is never changed by a reason


def test_look_at_is_the_union_of_the_reasons_and_no_reason_is_listed_empty():
    for pdf in (text_pdf(["a", "b"]), scan_pdf(pages=2), fixtures.statement_pdf(), _damaged_then_sound(),
                raw_pdf([(600, 800, 0, _PRINTED_FORM)], annot=_NOTE), form_pdf({"naam": "x"})):
        c = _convert(pdf)
        assert c.look_at == sorted({n for w in c.why for n in w["pages"]})
        assert all(w["pages"] for w in c.why) and [w["reason"] for w in c.why] == [r for r in _REASONS if r in _why(c)]


@pytest.mark.parametrize("build, reason", [
    (lambda: form_pdf({"naam": "Test Holding B.V."}), 4),
    (lambda: raw_pdf([(600, 800, 0, _PRINTED_FORM)], annot=_pen_cross(20)), 5),
    (lambda: raw_pdf([(600, 800, 90, _lines("1 0 0 1", 20, 700, 0, -20))]), 6),
    (lambda: _damaged_then_sound(), 7),
    (fixtures.statement_pdf, 3),
], ids=["form-field", "pen-mark", "rotated", "complaint", "background-picture"])
def test_a_text_page_is_listed_under_its_reason(build, reason):
    c = _convert(build())
    assert _states(c)[0] == "text" and _why(c) == {_REASONS[reason]: [1]}


@pytest.mark.parametrize("pdf", [scan_pdf(pages=1, hidden_text="Aanslag 2025"), fixtures.under_picture_pdf(),
                                 fixtures.mostly_picture_pdf(), raw_pdf([(300, 400, 0, "")])],
                         ids=["hidden-layer", "under-a-picture", "mostly-picture", "empty"])
def test_every_unreadable_page_is_not_read_yet_whichever_row_made_it_so(pdf):
    assert _why(_convert(pdf))[_REASONS[0]] == [1]


@pytest.mark.parametrize("lines, under, listed", [(10, 1, True), (11, 1, False), (6, 2, True), (6, 3, False)])
def test_a_tenth_up_to_half_of_the_glyphs_under_a_later_picture_is_listed(lines, under, listed):
    # A signature or a stamp over a typed block; from half on the page is refused instead.
    content = (fixtures.clauses(lines - under, top=780) + fixtures.clauses(under, top=200, first=50)
               + fixtures.picture(0, 0, 600, 240))
    c = _convert(raw_pdf([(600, 800, 0, content)]))
    assert (1 in _why(c).get(_REASONS[1], [])) is listed
    assert _states(c) == ["unreadable" if under * 2 >= lines else "text"]


@pytest.mark.parametrize("text, odd", [
    ("x" * 250, True),
    (("w" * 24 + " ") * 10, False),                       # one break per 25 characters
    (("w" * 24 + " ") * 9 + "w" * 25, True),              # one fewer
    (("w" * 24 + "\n") * 10, False),                      # a line break counts as a break
    ("x" * 199, False),                                   # too short to tell
    (("word " * 40)[:190] + "\ufffd" * 10, True),         # 5 % stand for an unknown glyph
    (("word " * 40)[:191] + "\ufffd" * 9, False),
    (("word " * 40)[:190] + "\ue000" * 10, True),         # private use
    (("word " * 40)[:190] + "\U000f0000" * 10, True),     # private use, past the first plane
], ids=["no-breaks", "a-break-per-25", "one-break-fewer", "line-breaks", "too-short", "unknown-5pc",
        "unknown-under-5pc", "private-use", "private-use-plane-15"])
def test_the_text_reads_oddly(text, odd):
    assert pdf_text._reads_oddly(text) is odd


def test_a_page_whose_text_reads_oddly_keeps_its_body():
    glued = "".join(fixtures.line("x" * 60, 700 - 14 * n, size=6) for n in range(4))
    c = _convert(raw_pdf([(600, 800, 0, glued)]))
    with pymupdf.open(stream=raw_pdf([(600, 800, 0, glued)]), filetype="pdf") as doc:
        as_extracted = doc[0].get_text(sort=True).strip()
    assert _states(c) == ["text"] and c.text_copy.pages[0].body == as_extracted and c.look_at == [1]


def test_small_images_lists_only_pages_not_already_on_look_at():
    logo = fixtures.picture(500, 700, 580, 780)                  # 1.3 % of the page
    pdf = raw_pdf([(600, 800, 0, fixtures.clauses(5) + logo),     # a logo: small_images
                   (600, 800, 0, fixtures.clauses(5)),            # nothing
                   (600, 800, 180, fixtures.clauses(5) + logo)])  # rotated: on look_at, so not here
    c = _convert(pdf)
    assert c.look_at == [3] and c.small_images == [1]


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
    assert len({render_page(pdf, 1)[0] for pdf in (unmarked, yes, no)}) == 3   # three different pages to the eye,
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


@pytest.mark.parametrize("flags, listed", [(2, False), (6, False), (4, True), (0, True)],
                         ids=["hidden", "hidden-and-printed", "printed", "no-flags"])
def test_a_form_field_the_pdf_marks_hidden_is_left_out_of_form_fields(flags, listed):
    # A signing tool's field that nobody sees on the page: its value is no part of what the page shows.
    pdf = raw_pdf([(300, 400, 0, _text("Signature"))], widget=fixtures.form_field("SignHere", "placeholder", flags))
    c = _convert(pdf)
    assert _states(c) == ["text"] and c.look_at == [1]
    body = c.text_copy.pages[0].body
    assert ("Form fields:\n- SignHere: placeholder" in body) is listed
    assert listed or body == "Signature"      # a hidden field is not drawn either: nothing of it is on the page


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


def _pixmap(rendered):
    data, kind = rendered
    return pymupdf.Pixmap(data), kind


def _within_the_models_limits(pix) -> bool:
    return max(pix.width, pix.height) <= 2576 and math.ceil(pix.width / 28) * math.ceil(pix.height / 28) <= 4784


def test_render_page():
    data, kind = render_page(scan_pdf(pages=1), 1)
    assert kind == "png" and data.startswith(b"\x89PNG") and _within_the_models_limits(pymupdf.Pixmap(data))
    with pytest.raises(PdfError): render_page(text_pdf(["a"]), 2)


def test_the_limits_are_the_models():
    assert (pdf_text.MAX_SIDE, pdf_text.MAX_TILES, pdf_text.MAX_BYTES) == (2576, 4784, 3_500_000)
    assert (pdf_text.WHOLE_DPI, pdf_text.PART_DPI) == (200, 300)


def test_a_small_page_comes_out_at_200_dpi():
    pix, _ = _pixmap(render_page(raw_pdf([(300, 400, 0, _text("a"))]), 1))      # 300 x 400 pt
    assert (pix.width, pix.height) == (834, 1112)


@pytest.mark.parametrize("part, dpi", [(None, (194, 200)), ("top", (260, 270)), ("bottom", (260, 270))])
def test_an_a4_page_comes_out_as_large_as_the_model_takes_it(part, dpi):
    # Whole: about 196 dpi, held back by the visual tokens; a half: about 265 dpi.
    pix, kind = _pixmap(render_page(text_pdf(["a"]), 1, part))                   # A4: 595.3 x 841.9 pt
    assert kind == "png" and _within_the_models_limits(pix)
    assert dpi[0] <= pix.width / 595.3 * 72 <= dpi[1]
    bigger = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, round(pix.width * 1.02), round(pix.height * 1.02)), False)
    assert not _within_the_models_limits(bigger)                                  # a step larger would not fit
    assert abs(pix.height / pix.width - (841.9 if part is None else 841.9 * 0.55) / 595.3) < 0.01


def test_render_page_scales_a_large_page_down():
    doc = pymupdf.open(); doc.new_page(width=2384, height=3370)  # A0
    pix, _ = _pixmap(render_page(doc.tobytes(), 1))
    assert _within_the_models_limits(pix) and pix.width > 1400


@pytest.mark.parametrize("width, height", [(3000, 300), (300, 3000), (1, 1), (14400, 14400)])
def test_any_page_shape_comes_out_inside_the_limits(width, height):
    doc = pymupdf.open(); doc.new_page(width=width, height=height)
    for part in (None, "top", "bottom"):
        pix, _ = _pixmap(render_page(doc.tobytes(), 1, part))
        assert _within_the_models_limits(pix), (part, pix.width, pix.height)


def _dark_on_top(rotate):
    """A page whose top 40 %, as it shows, is black, at any /Rotate."""
    doc = pymupdf.open(); page = doc.new_page(width=600, height=800); page.set_rotation(rotate)
    shown = page.rect
    page.draw_rect(pymupdf.Rect(shown.x0, shown.y0, shown.x1, shown.y0 + 0.4 * shown.height) * page.derotation_matrix,
                   color=None, fill=(0, 0, 0))
    return doc.tobytes()


def _dark(pix, share):
    """Whether the pixel in the middle of the row at ``share`` of the height is black."""
    return pix.pixel(pix.width // 2, int(share * (pix.height - 1)))[0] < 128


@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
def test_a_part_is_the_top_or_the_bottom_half_as_the_page_shows_and_the_two_share_a_tenth(rotate):
    pdf = _dark_on_top(rotate)
    whole, _ = _pixmap(render_page(pdf, 1))
    top, _ = _pixmap(render_page(pdf, 1, "top"))
    bottom, _ = _pixmap(render_page(pdf, 1, "bottom"))
    assert [_dark(whole, s) for s in (0.05, 0.35, 0.45, 0.95)] == [True, True, False, False]
    # The top is the page from 0 to 55 %: dark to 40 / 55 of the way down.
    assert [_dark(top, s) for s in (0.05, 0.7, 0.75, 0.95)] == [True, True, False, False]
    # The bottom is the page from 45 % to the end: light all the way.
    assert [_dark(bottom, s) for s in (0.02, 0.5, 0.98)] == [False, False, False]
    for half in (top, bottom):
        assert abs(half.height / whole.height * whole.width / half.width - 0.55) < 0.01


@pytest.mark.parametrize("part", ["middle", "Top", "", "left"])
def test_any_other_part_is_refused_with_a_sentence(part):
    with pytest.raises(PdfError) as e: render_page(text_pdf(["a"]), 1, part)
    assert e.value.code == "bad_part" and str(e.value) == 'part must be "top" or "bottom", or left out for the whole page.'


@pytest.fixture(scope="module")
def noisy():
    return fixtures.noise_pdf()


def test_a_noisy_page_that_does_not_fit_as_png_comes_back_smaller_and_says_its_type(noisy):
    data, kind = render_page(noisy, 1)
    pix = pymupdf.Pixmap(data)
    assert kind == "jpeg" and data.startswith(b"\xff\xd8") and len(data) <= 3_500_000
    assert _within_the_models_limits(pix)
    # As PNG at that size it would not have fit: the type is what the bytes are.
    with pymupdf.open(stream=noisy, filetype="pdf") as doc:
        zoom = pix.width / doc[0].rect.width
        assert len(doc[0].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")) > 3_500_000


def test_until_it_fits_each_try_is_three_quarters_of_the_last(noisy, monkeypatch):
    full, _ = _pixmap(render_page(noisy, 1))
    monkeypatch.setattr(pdf_text, "MAX_BYTES", 250_000)
    data, kind = render_page(noisy, 1)
    pix = pymupdf.Pixmap(data)
    assert len(data) <= 250_000 and kind in ("png", "jpeg")
    steps = math.log(pix.width / full.width) / math.log(0.75)
    assert steps >= 1 and abs(steps - round(steps)) < 0.05


@pytest.mark.parametrize("page", [0, -1, 7])
def test_render_page_that_does_not_exist(page):
    with pytest.raises(PdfError) as e: render_page(text_pdf(["a", "b", "c"]), page)
    assert e.value.code == "no_such_page" and str(e.value) == f"This PDF has 3 pages; there is no page {page}."


def test_render_errors():
    with pytest.raises(PdfError) as e: render_page(b"hello", 1)
    assert e.value.code == "not_a_pdf"
    with pytest.raises(PdfError) as e: render_page(encrypted_pdf(), 1)
    assert e.value.code == "needs_password"


# --- a text page keeps the body v0.1.0 gave it ---------------------------------
# Every fixture page that is `text` in v0.1.0 and in 0.1.1. The bodies in
# _V010_BODIES were made by v0.1.0's convert (tag v0.1.0, server/pdf_text.py)
# from these same PDFs, and are kept here as they came out.

def _strip(rotate=0, crop=False, unit=1):
    off = 50 if crop else 0
    width, height = 1000 - 2 * off, 400 - 2 * off
    content = (f"q {width} 0 0 {0.3 * height} {off} {off} cm /I Do Q "
               f"BT /F 12 Tf {off + 20} {off + height - 40} Td (Sheet 01) Tj ET")
    entries = f"/UserUnit {unit} " + (f"/CropBox [{off} {off} {1000 - off} {400 - off}]" if crop else "")
    return raw_pdf([(1000, 400, rotate, content)], page=entries)


def _broken_xref():
    pdf = raw_pdf([(300, 400, 0, _text("one")), (300, 400, 0, _text("two"))])
    at = pdf.rindex(b"startxref\n") + len(b"startxref\n")
    return pdf[:at] + b"7" + pdf[at:]


_PINNED = {
    "two-pages": lambda: text_pdf(["First page", "Second page"]),
    "image-40-twice": lambda: images_pdf([(0, 0, 1, 0.4), (0, 0, 1, 0.4)]),
    "image-past-edge": lambda: images_pdf([(0, -0.6, 1, 0.4)]),
    "image-30": lambda: images_pdf([(0, 0, 1, 0.3)]),
    "image-12": lambda: images_pdf([(0, 0, 1, 0.12)]),
    "image-8": lambda: images_pdf([(0, 0, 1, 0.08)]),
    "strip": lambda: _strip(),
    "strip-90-crop-unit4": lambda: _strip(90, True, 4),
    "strip-270-crop": lambda: _strip(270, True),
    "turned-180": lambda: raw_pdf([(600, 800, 180, _lines("-1 0 0 -1", 580, 100, 0, 20))]),
    "turned-90": lambda: raw_pdf([(600, 800, 90, _lines("0 1 -1 0", 100, 20, 20, 0))]),
    "turned-270": lambda: raw_pdf([(600, 800, 270, _lines("0 -1 1 0", 500, 780, -20, 0))]),
    "only-turned": lambda: raw_pdf([(600, 800, 90, _lines("1 0 0 1", 20, 700, 0, -20))]),
    "by-position": lambda: raw_pdf([(600, 800, 0, "".join(_text(t, y=y) for t, y in zip(_LINES[::-1], (660, 680, 700))))]),
    "printed-form": lambda: raw_pdf([(600, 800, 0, _PRINTED_FORM)]),
    "pen-cross": lambda: raw_pdf([(600, 800, 0, _PRINTED_FORM)], annot=_pen_cross(20)),
    "highlight": lambda: raw_pdf([(600, 800, 0, _PRINTED_FORM)], annot=_HIGHLIGHT),
    "note": lambda: raw_pdf([(600, 800, 0, _PRINTED_FORM)], annot=_NOTE),
    "link": lambda: raw_pdf([(600, 800, 0, _PRINTED_FORM)], annot=_LINK),
    "damaged": _damaged_then_sound,
    "broken-xref": _broken_xref,
    "fill-and-stroke": lambda: raw_pdf([(300, 800, 0, _text("Invoice 1234567890", mode=2))]),
    "form-name": lambda: form_pdf({"naam": "Test Holding B.V."}),
    "form-empty": lambda: form_pdf({"naam": ""}),
    "form-ticked": lambda: form_pdf({"akkoord": True}),
    "form-not-ticked": lambda: form_pdf({"akkoord": False}),
    "form-off": lambda: form_pdf({"Power": "Off"}),
    "list-box": lambda: raw_pdf([(300, 400, 0, _text("Approved suppliers"))], widget=_LIST_BOX.format(chosen="(One)(Three)", at="0 2")),
    "text-field-off": lambda: raw_pdf([(300, 400, 0, _text("Switch"))], widget=_FIELD.format(kind="Tx", value="Off")),
    "box-off": lambda: raw_pdf([(300, 400, 0, _text("Switch"))], widget=_FIELD.format(kind="Btn", value="Off")),
    "printed-field": lambda: raw_pdf([(300, 400, 0, _text("Signature"))], widget=fixtures.form_field("SignHere", "placeholder", 4)),
    "picture-then-text": lambda: raw_pdf([(300, 400, 0, "q 300 0 0 120 0 0 cm /I Do Q BT /F 12 Tf 20 300 Td (Total 900) Tj ET")]),
    "a-third-under": lambda: raw_pdf([(600, 800, 0, fixtures.clauses(4) + fixtures.clauses(2, top=200, first=20)
                                       + fixtures.picture(0, 0, 600, 240))]),
    "picture-first": lambda: raw_pdf([(600, 800, 0, fixtures.picture(0, 0, 600, 240) + fixtures.clauses(3)
                                       + fixtures.clauses(3, top=200, first=20))]),
    "insert-text": lambda: text_pdf([f"Page {n}" for n in range(1, 6)]),
}

_V010_BODIES = {
    'two-pages': ['First page', 'Second page'],
    'image-40-twice': ['Aanslag 2025'],
    'image-past-edge': ['Aanslag 2025'],
    'image-30': ['Aanslag 2025'],
    'image-12': ['Aanslag 2025'],
    'image-8': ['Aanslag 2025'],
    'strip': ['Sheet 01'],
    'strip-90-crop-unit4': ['Sheet 01'],
    'strip-270-crop': ['Sheet 01'],
    'turned-180': ['Alice owes Bob\nthe sum of 100 euro\npayable in June'],
    'turned-90': ['Alice owes Bob\nthe sum of 100 euro\npayable in June'],
    'turned-270': ['Alice owes Bob\nthe sum of 100 euro\npayable in June'],
    'only-turned': ['Alice owes Bob\nthe sum of 100 euro\npayable in June'],
    'by-position': ['Alice owes Bob\nthe sum of 100 euro\npayable in June'],
    'printed-form': ['Renew the lease?\n\n\n      Yes          No'],
    'pen-cross': ['Renew the lease?\n\n\n      Yes          No'],
    'highlight': ['Renew the lease?\n\n\n      Yes          No'],
    'note': ['Renew the lease?\n\n\n      Yes          No\n\n                               agreed, JB'],
    'link': ['Renew the lease?\n\n\n      Yes          No'],
    'damaged': ['kept', 'sound'],
    'broken-xref': ['one', 'two'],
    'fill-and-stroke': ['Invoice 1234567890'],
    'form-name': ['Aangifte\n\n           Test Holding B.V.\n\nForm fields:\n- naam: Test Holding B.V.'],
    'form-empty': ['Aangifte'],
    'form-ticked': ['Aangifte\n\n       3\n\nForm fields:\n- akkoord: Yes'],
    'form-not-ticked': ['Aangifte'],
    'form-off': ['Aangifte\n\n            Off\n\nForm fields:\n- Power: Off'],
    'list-box': ['One\nTwo\nThree\n\n\n\n\n\nApproved suppliers'],
    'text-field-off': ['Off\n\n\n\n\n\nSwitch\n\nForm fields:\n- Power: Off'],
    'box-off': ['Switch'],
    'printed-field': ['placeholder\n\n\n\n\n\nSignature\n\nForm fields:\n- SignHere: placeholder'],
    'picture-then-text': ['Total 900'],
    'a-third-under': ['00 The parties agree to the terms below and sign this page\n01 The parties agree to the terms below and sign this page\n02 The parties agree to the terms below and sign this page\n03 The parties agree to the terms below and sign this page\n\n\n\n\n\n20 The parties agree to the terms below and sign this page\n21 The parties agree to the terms below and sign this page'],
    'picture-first': ['00 The parties agree to the terms below and sign this page\n01 The parties agree to the terms below and sign this page\n02 The parties agree to the terms below and sign this page\n\n\n\n\n\n20 The parties agree to the terms below and sign this page\n21 The parties agree to the terms below and sign this page\n22 The parties agree to the terms below and sign this page'],
    'insert-text': ['Page 1', 'Page 2', 'Page 3', 'Page 4', 'Page 5'],
}


def test_every_page_that_is_text_in_both_versions_keeps_the_body_v010_gave_it():
    compared = 0
    for name, build in _PINNED.items():
        pages = _convert(build()).text_copy.pages
        assert len(pages) == len(_V010_BODIES[name]), name
        for page, old in zip(pages, _V010_BODIES[name]):
            assert page.state == "text", name
            assert page.body == old, name
            compared += 1
    assert compared == sum(len(bodies) for bodies in _V010_BODIES.values()) >= 40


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


# --- review round 1 of the 0.1.1 change ----------------------------------------

_TWO_UP = "/CropBox [0 0 330 800]"  # the page shows only its left part


def _right_side(lines: int, mode: int = 0) -> str:
    return "".join(fixtures.line(f"{n:02d} text the page does not show", 760 - 14 * n, mode, x=340) for n in range(lines))


def test_text_outside_the_part_of_the_page_that_shows_does_not_count():
    # A two-up scan cropped to its left half: the reading behind the picture is
    # all of the text the page gives, however much text lies outside the crop.
    content = fixtures.clauses(5) + _right_side(40) + fixtures.picture(0, 0, 330, 800)
    c = _convert(raw_pdf([(600, 800, 0, content)], page=_TWO_UP))
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == ""
    # The same without the crop: a fifth of the text is under the picture, and the page keeps its text.
    whole = _convert(raw_pdf([(600, 800, 0, content)]))
    assert _states(whole) == ["text"] and whole.why[0]["reason"] == pdf_text.REASONS[1]


def test_hidden_text_refuses_the_page_wherever_it_stands():
    # Text extraction takes in a glyph that only reaches into the page, so where a hidden
    # glyph stands is not asked: the page is read from its image.
    below_the_edge = fixtures.line("Visible normal text", 25) + fixtures.line("HIDDEN OCR HERE", -5, mode=3, size=12)
    c = _convert(raw_pdf([(200, 100, 0, below_the_edge)]))
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == "" and c.look_at == [1]
    cropped = fixtures.line("Invoice", 160) + fixtures.line("EUR 590", 99, mode=3, size=12)
    c = _convert(raw_pdf([(200, 200, 0, cropped)], page="/CropBox [10 100 180 190]"))
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == ""
    far_off = fixtures.clauses(5) + _right_side(3, mode=3)
    assert _states(_convert(raw_pdf([(600, 800, 0, far_off)], page=_TWO_UP))) == ["unreadable"]


def test_a_glyph_that_reaches_into_the_page_counts_as_its_text():
    # Five lines whose baseline is just under the bottom edge are in the page's text; a picture drawn
    # over them afterwards puts all of the page's text under it.
    lines = "".join(fixtures.line(f"{n:02d} The parties agree to the terms below and sign", -3, x=20 + n * 0, size=12) for n in range(1))
    c = _convert(raw_pdf([(600, 800, 0, lines + fixtures.picture(0, -20, 600, 400))]))
    assert c.text_copy.pages[0].state == "unreadable" and c.text_copy.pages[0].body == ""


def test_text_drawn_with_no_opacity_is_hidden_text():
    # Another way a tool stores a reading nobody sees: fully transparent text.
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    page.insert_text((40, 60), "Statement of account")
    page.insert_text((40, 120), "Balance due 9876", fill_opacity=0)
    c = _convert(fixtures._doc_bytes(doc))
    assert _states(c) == ["unreadable"] and c.text_copy.pages[0].body == "" and c.look_at == [1]


def test_text_drawn_again_over_the_picture_is_not_under_it():
    # The same glyphs before and after the picture: what counts is the last time each is drawn.
    content = fixtures.clauses(5) + fixtures.full_picture() + fixtures.clauses(5)
    c = _convert(raw_pdf([(600, 800, 0, content)]))
    assert _states(c) == ["text"] and "The" in c.text_copy.pages[0].body and not c.why[0]["reason"] == pdf_text.REASONS[1]


@pytest.mark.parametrize("flags, listed", [("", True), ("/F 4", True), ("/F 2", False)])
def test_a_form_field_written_into_the_page_itself_is_read_like_any_other(flags, listed):
    # A field with no object of its own (v0.1.0 read it; its hidden flag is read from the field itself).
    inline = f"/Annots [<< /Subtype /Widget /FT /Tx {flags} /Rect [20 20 160 60] /V (bob) /T (Account) >>]"
    c = _convert(raw_pdf([(300, 400, 0, _text("Signature"))], page=inline))
    assert _states(c) == ["text"] and c.look_at == [1]
    assert ("- Account: bob" in c.text_copy.pages[0].body) is listed


def test_a_space_nobody_sees_hides_nothing():
    # Some word processors write the spaces of a line with no opacity, or invisibly:
    # a space holds no reading, so it neither refuses a page nor counts as text under a picture.
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    page.insert_text((40, 60), "Statement of account for the year")
    page.insert_text((40, 120), "     ", fill_opacity=0)
    c = _convert(fixtures._doc_bytes(doc))
    assert _states(c) == ["text"] and c.look_at == [] and "Statement of account" in c.text_copy.pages[0].body
    invisible = _convert(raw_pdf([(600, 800, 0, fixtures.clauses(5) + fixtures.line("   ", 200, mode=3))]))
    assert _states(invisible) == ["text"] and invisible.look_at == []


def test_a_hidden_flag_kept_in_an_object_of_its_own_still_hides_the_field():
    doc = pymupdf.open(stream=form_pdf({"secret": "SECRET"}), filetype="pdf")
    widget = next(doc[0].widgets())
    flag = doc.get_new_xref()
    doc.update_object(flag, "2")
    doc.xref_set_key(widget.xref, "F", f"{flag} 0 R")
    c = _convert(fixtures._doc_bytes(doc))
    assert "SECRET" not in c.text_copy.pages[0].body and c.look_at == [1]


@pytest.mark.parametrize("alpha, state", [(0, "unreadable"), (0.5, "text"), (1, "text")])
def test_a_group_drawn_with_no_opacity_refuses_the_page(alpha, state):
    # The trace gives the group's text an opacity of 1; the group itself is drawn with none.
    c = _convert(fixtures.group_pdf(alpha))
    assert _states(c) == [state]
    assert ("9000" in c.text_copy.pages[0].body) is (state == "text")
