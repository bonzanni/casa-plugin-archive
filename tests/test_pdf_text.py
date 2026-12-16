import hashlib
import os
import subprocess
import sys

import pymupdf
import pytest

from cards import unescape
from fixtures import (empty_pdf, encrypted_pdf, form_pdf, images_pdf, labelled_pdf, odd_labelled_pdf,
                      raw_pdf, scan_pdf, text_pdf)
from pdf_text import IMAGE_SHARE, INVISIBLE_SHARE, LOOK_SHARE, PdfError, convert, render_page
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


@pytest.mark.parametrize("crop", [False, True])
@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
@pytest.mark.parametrize("width, state", [(0.55, "scan"), (0.45, "text")])
def test_a_strip_covers_the_same_share_at_every_rotation(width, state, rotate, crop):
    c = _convert(images_pdf([(0, 0, width, 1)], rotate=rotate, crop=crop))
    assert _states(c) == [state] and c.look_at == [1]


def test_invisible_text_on_a_page_with_no_image_is_a_scan_to_look_at():
    c = _convert(raw_pdf([(300, 400, 0, _text("ghost", mode=3))]))
    assert _states(c) == ["scan"] and c.look_at == [1] and c.text_copy.header["text_status"] == "scan"


@pytest.mark.parametrize("hidden, shown, state", [(95, 5, "scan"), (90, 10, "scan"), (85, 15, "text")])
def test_nearly_all_of_the_text_has_to_be_invisible(hidden, shown, state):
    assert INVISIBLE_SHARE == 0.9
    page = _text("h" * hidden, mode=3, y=200) + _text("s" * shown, y=100)
    c = _convert(raw_pdf([(900, 400, 0, page)]))
    assert _states(c) == [state] and c.look_at == ([1] if state == "scan" else [])


def test_one_invisible_word_on_a_page_of_real_text_changes_nothing():
    doc = pymupdf.open(); page = doc.new_page()
    page.insert_text((72, 100), "The parties agree as follows, and so on for a full line of text.")
    page.insert_text((72, 400), "DRAFT", render_mode=3)
    c = _convert(doc.tobytes())
    assert _states(c) == ["text"] and c.look_at == []


def test_an_empty_page_is_unreadable():
    c = _convert(raw_pdf([(300, 400, 0, "")]))
    assert _states(c) == ["unreadable"] and c.look_at == [1]


# --- look_at is a wider hint than the state -----------------------------------

@pytest.mark.parametrize("share, looked", [(0.3, True), (0.12, True), (0.08, False)])
def test_a_page_with_a_sizeable_image_is_worth_a_look_and_stays_text(share, looked):
    assert LOOK_SHARE == 0.1
    c = _convert(images_pdf([(0, 0, 1, share)]))        # a pasted scan, or a logo
    assert _states(c) == ["text"] and c.look_at == ([1] if looked else [])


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


def test_form_values_reach_the_text():
    c = convert(form_pdf({"naam": "Test Holding B.V."}), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert "- naam: Test Holding B.V." in c.text_copy.pages[0].body and c.look_at == [1]


def test_empty_form_fields_are_left_out():
    c = convert(form_pdf({"naam": ""}), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert "Form fields:" not in c.text_copy.pages[0].body and c.look_at == []


def test_a_box_that_is_not_ticked_is_left_out_and_a_ticked_one_is_listed():
    c = _convert(form_pdf({"akkoord": False}))
    assert "Form fields:" not in c.text_copy.pages[0].body and c.look_at == []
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
    assert "Form fields:" not in c.text_copy.pages[0].body and c.look_at == []


def test_printed_page_labels():
    c = convert(labelled_pdf(), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert [p.printed for p in c.text_copy.pages] == ["i", "ii", "1"]


def test_printed_labels_that_cannot_be_written_are_dropped():
    # Labels: "a|b", " " (blank), "3" (= the page number), " iv ", "x]y", "c\nd", "e\\f":
    # every one but "3" is a prefix, and a label with a prefix is never kept.
    c = convert(odd_labelled_pdf(), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert [p.printed for p in c.text_copy.pages] == [None] * 7
    assert len(parse(render(c.text_copy)).pages) == 7


def _labelled(rules: str, pages: int = 2) -> list:
    pdf = raw_pdf([(300, 400, 0, _text(f"Page {n}")) for n in range(1, pages + 1)],
                  catalog=f"/PageLabels << /Nums [{rules}] >>")
    return [p.printed for p in _convert(pdf).text_copy.pages]


@pytest.mark.parametrize("rule, printed", [
    ("<< /S /r >>", ["i", "ii"]),
    ("<< /S /R >>", ["I", "II"]),
    ("<< /S /A >>", ["A", "B"]),
    ("<< /S /D /St 7 >>", ["7", "8"]),
    ("<< /S /D >>", [None, None]),                 # the page number itself
    ("<< >>", [None, None]),                       # a rule with no numbering: an empty label
    ("<< /St 4 >>", [None, None]),
])
def test_plain_numbering_is_kept(rule, printed):
    assert _labelled(f"0 {rule}") == printed


@pytest.mark.parametrize("prefix", [
    "(A/B-)",              # PyMuPDF reads this as "A"
    "<FEFF0041002D>",      # "A-" in UTF-16, which PyMuPDF gives back as the hex itself
    "(/x-)",               # PyMuPDF reads this as no prefix at all
    "(A.1.-)", "(A[1-)", "(A-)", "(A)", "(Bijlage )",
])
@pytest.mark.parametrize("style", ["/S /D", "/S /r /St 5", ""])
def test_a_label_with_a_prefix_is_never_kept(prefix, style):
    assert _labelled(f"0 << /P {prefix} {style} >>") == [None, None]


def test_a_rule_that_names_its_type_is_not_trusted():
    # PyMuPDF 1.28.2 reads "/Type /PageLabel" as the prefix "ageLabel".
    assert _labelled("0 << /Type /PageLabel /S /r >>") == [None, None]


def test_pages_before_the_first_label_rule_have_no_label():
    assert _labelled("1 << /S /r >>", pages=3) == [None, "i", "ii"]


def test_no_kept_label_holds_a_character_google_docs_escapes():
    # Docs puts a backslash before [ ] | and before a full stop that follows a
    # digit. A kept label is ASCII letters and digits only, so a text copy a
    # person opened in Docs still parses.
    c = _convert(raw_pdf([(300, 400, 0, _text("one")), (300, 400, 0, _text("two"))],
                         catalog="/PageLabels << /Nums [0 << /P (A.1.-) /S /D >> 1 << /S /r /St 4 >>] >>"))
    assert [p.printed for p in c.text_copy.pages] == [None, "iv"]
    saved_by_docs = render(c.text_copy).replace("[", "\\[").replace("]", "\\]").replace("|", "\\|")
    assert "\\[p.2 \\| printed iv\\]" in saved_by_docs
    assert [p.printed for p in parse(saved_by_docs).pages] == [None, "iv"]
    for page in c.text_copy.pages:
        assert page.printed is None or unescape(page.printed) == page.printed and page.printed.isalnum()


def test_no_printed_labels():
    c = convert(text_pdf(["a", "b"]), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert [p.printed for p in c.text_copy.pages] == [None, None]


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
