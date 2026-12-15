import hashlib
import os
import subprocess
import sys

import pymupdf
import pytest

from fixtures import (empty_pdf, encrypted_pdf, form_pdf, images_pdf, labelled_pdf, odd_labelled_pdf,
                      scan_pdf, text_pdf)
from pdf_text import IMAGE_SHARE, PdfError, convert, render_page
from textcopy import parse, render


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
    assert c.text_copy.pages[0].state == state and c.look_at == ([1] if state == "scan" else [])


def test_form_values_reach_the_text():
    c = convert(form_pdf({"naam": "Test Holding B.V."}), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert "- naam: Test Holding B.V." in c.text_copy.pages[0].body and c.look_at == [1]


def test_empty_form_fields_are_left_out():
    c = convert(form_pdf({"naam": ""}), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert "Form fields:" not in c.text_copy.pages[0].body and c.look_at == []


def test_printed_page_labels():
    c = convert(labelled_pdf(), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert [p.printed for p in c.text_copy.pages] == ["i", "ii", "1"]


def test_printed_labels_that_cannot_be_written_are_dropped():
    # Labels: "a|b", " " (blank), "3" (= the page number), " iv " (trimmed), "x]y", "c\nd", "e\\f".
    c = convert(odd_labelled_pdf(), "th-1", "x.pdf", "2026-12-15", "0.1.0")
    assert [p.printed for p in c.text_copy.pages] == [None, None, None, "iv", None, None, None]
    assert len(parse(render(c.text_copy)).pages) == 7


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
