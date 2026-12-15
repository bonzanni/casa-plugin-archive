import dataclasses

import pytest

from textcopy import Page, TextCopy, TextCopyError, parse, render, set_identity, set_page, text_status


def tc(*pages):
    return TextCopy(header={"id": "th-91be07", "source": "50-Contracts/x_th-91be07.pdf", "source_sha256": "9" * 64,
                            "total_pages": str(len(pages)), "text_status": "", "converter": "casa-archive 0.1.0 (PyMuPDF 1.28.2)",
                            "made": "2026-12-15"}, pages=list(pages))


def test_round_trip():
    a = tc(Page(1, "text", "Clause 1"), Page(2, "scan", "Signed in Utrecht", printed="ii"), Page(3, "unreadable", ""))
    assert parse(render(a)) == dataclasses.replace(a, header={**a.header, "text_status": "partial"})


def test_marker_lines():
    out = render(tc(Page(1, "text", "a"), Page(2, "scan", "b", printed="ii")))
    assert "\n[p.1]\n" in out and "\n[p.2 | printed ii | scan]\n" in out


def test_body_line_that_looks_like_a_marker():                 # Review Focus 1
    a = tc(Page(1, "text", "see the annex\n[p.3]\nfor details"), Page(2, "text", "end"))
    assert len(parse(render(a)).pages) == 2 and parse(render(a)).pages[0].body == a.pages[0].body
    assert "\n\\[p.3]\n" in render(a)


def test_markers_saved_by_google_docs():                       # Review Focus 2
    docs = render(tc(Page(1, "text", "a"), Page(2, "scan", "b"))).replace("[p.1]", "\\[p.1\\]").replace("[p.2 | scan]", "\\[p.2 \\| scan\\]")
    assert [p.state for p in parse(docs).pages] == ["text", "scan"]


def test_google_docs_form_with_printed_number():
    docs = render(tc(Page(1, "scan", "a", printed="iv"))).replace("[p.1 | printed iv | scan]", "\\[p.1 \\| printed iv \\| scan\\]")
    assert parse(docs).pages == [Page(1, "scan", "a", printed="iv")]


@pytest.mark.parametrize("line", [
    "[p.3]", "\\[p.3]", "\\\\[p.3]", "\\\\\\[p.3]",
    "[p.3 | scan]", "\\[p.3 \\| scan\\]", "\\\\[p.3 \\| scan\\]",
    "[p.3 | printed iv | unreadable]", "[p.3]  ",
])
def test_body_lines_shaped_like_markers_round_trip(line):
    a = tc(Page(1, "text", f"before\n{line}\nafter"), Page(2, "text", line), Page(3, "text", "end"))
    back = parse(render(a))
    assert [p.body for p in back.pages] == [p.body for p in a.pages]
    assert [p.state for p in back.pages] == ["text"] * 3


def test_backslash_line_not_marker_shaped_is_untouched():
    a = tc(Page(1, "text", "\\[not a marker]\n\\n C:\\dir"))
    assert "\n\\[not a marker]\n" in render(a)
    assert parse(render(a)).pages[0].body == a.pages[0].body


def test_empty_body_page():
    a = tc(Page(1, "unreadable", ""), Page(2, "text", "x"))
    out = render(a)
    assert "\n[p.1 | unreadable]\n\n[p.2]\n\nx\n" in out
    assert out.endswith("x\n") and not out.endswith("\n\n")
    assert parse(out).pages[0] == Page(1, "unreadable", "")


def test_last_page_empty_ends_with_one_newline():
    out = render(tc(Page(1, "text", "x"), Page(2, "unreadable", "")))
    assert out.endswith("[p.2 | unreadable]\n") and not out.endswith("\n\n")


def test_layout_and_header():
    out = render(tc(Page(1, "text", "a")))
    assert out.startswith('```yaml\nid: "th-91be07"\nsource: "50-Contracts/x_th-91be07.pdf"\n')
    assert '\ntext_status: "text-layer"\n' in out
    assert out.endswith('made: "2026-12-15"\n```\n\n[p.1]\n\na\n')


def test_blank_lines_around_body_are_not_kept_and_inner_ones_are():
    a = tc(Page(1, "text", "\n\nfirst\n\n\nsecond\n\n"))
    assert parse(render(a)).pages[0].body == "first\n\n\nsecond"


def test_header_values_with_quotes_and_backslashes_round_trip():
    a = tc(Page(1, "text", "a"))
    a.header["source"] = 'dir/"odd" \\ name.pdf'
    assert parse(render(a)).header["source"] == a.header["source"]


def test_render_does_not_mutate():
    a = tc(Page(1, "text", "[p.2]"))
    before = dataclasses.replace(a, header=dict(a.header), pages=list(a.pages))
    render(a)
    assert a == before


def test_status_follows_the_pages():
    assert text_status([Page(1, "text", "a")]) == "text-layer"
    assert text_status([Page(1, "text", "a"), Page(2, "scan", "b")]) == "scan"
    assert text_status([Page(1, "scan", "a"), Page(2, "unreadable", "")]) == "partial"


def test_set_page_and_identity():
    b = set_page(tc(Page(1, "unreadable", "")), 1, "Aanslag 2025", "scan")
    assert b.pages[0] == Page(1, "scan", "Aanslag 2025") and text_status(b.pages) == "scan"
    assert set_identity(b, "th-7c21e4", "30-Tax/2025/x_th-7c21e4.pdf").header["id"] == "th-7c21e4"
    with pytest.raises(TextCopyError): set_page(b, 9, "x", "scan")
    with pytest.raises(TextCopyError): set_page(b, 1, "x", "text")


def test_set_page_and_identity_return_new_objects():
    a = tc(Page(1, "unreadable", ""), Page(2, "text", "b"))
    b = set_page(a, 1, "x", "scan")
    assert a.pages[0] == Page(1, "unreadable", "") and b is not a
    c = set_identity(b, "th-7c21e4", "30-Tax/y.pdf")
    assert b.header["id"] == "th-91be07" and c.header["source"] == "30-Tax/y.pdf"
    assert parse(render(c)).header["id"] == "th-7c21e4"


def test_error_codes():
    b = tc(Page(1, "text", "a"))
    for call, code in [(lambda: set_page(b, 9, "x", "scan"), "no_such_page"), (lambda: set_page(b, 1, "x", "text"), "bad_state")]:
        with pytest.raises(TextCopyError) as e:
            call()
        assert e.value.code == code


def test_no_header():
    for text in ["", "[p.1]\n\na\n", "```yaml\nid: \"x\"\n"]:
        with pytest.raises(TextCopyError) as e:
            parse(text)
        assert e.value.code == "no_header"


def test_page_gap():
    good = render(tc(Page(1, "text", "a"), Page(2, "text", "b"), Page(3, "text", "c")))
    for bad in [good.replace("[p.2]\n\nb\n\n", ""),                  # missing page
                good.replace("[p.3]", "[p.2]"),                       # repeated number
                good.replace("[p.2]\n\nb\n\n[p.3]\n\nc", "[p.3]\n\nc\n\n[p.2]\n\nb"),   # out of order
                good.replace('total_pages: "3"', 'total_pages: "4"')]:
        with pytest.raises(TextCopyError) as e:
            parse(bad)
        assert e.value.code == "page_gap"


def test_crlf_and_bom_are_read():
    out = "\ufeff" + render(tc(Page(1, "text", "a\nb"))).replace("\n", "\r\n")
    assert parse(out).pages[0].body == "a\nb"


@pytest.mark.parametrize("body", ["a\r[p.2]\rb", "a\r\n[p.2]", "x\ry\r\nz"])
def test_carriage_returns_in_a_body_read_back_as_newlines(body):
    a = tc(Page(1, "text", body), Page(2, "text", "end"))
    back = parse(render(a))
    assert len(back.pages) == 2
    assert back.pages[0].body == body.replace("\r\n", "\n").replace("\r", "\n")
    assert back.pages[1].body == "end"
