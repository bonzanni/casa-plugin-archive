import asyncio
import base64
import datetime
import hashlib
import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import archive_server
import casa_handoff
import index
import pdf_text
from archive_server import check, index_row, page_image, pdf_to_text, read_reference, set_page_text
from fixtures import card, index_with, noise_pdf, raw_pdf, scan_pdf, text_pdf
from mcp.server.mcpserver.exceptions import ToolError
from register_fixtures import START_WORDS, WORDS, checked_bytes
from textcopy import parse

ROOT = Path(__file__).resolve().parent.parent
TOOLS = (read_reference, pdf_to_text, page_image, set_page_text, check, index_row)


def put(handoff, name, data):
    return casa_handoff.publish("google-drive", name, data=data)["path"]


def one_sentence(message: str) -> str:
    assert message and "\n" not in message and "Traceback" not in message
    assert "Error" not in message and message[0].isupper() and message.endswith(".")
    return message


# --- the brief's cases --------------------------------------------------------

def test_pdf_to_text_then_fix_a_page_then_name_it(handoff):
    pdf = put(handoff, "scan.pdf", scan_pdf(pages=2))
    r = json.loads(pdf_to_text(pdf, "th-000000", "_inbox/scan.pdf"))
    assert r["pages"] == 2 and r["look_at"] == [1, 2] and r["text_status"] == "partial"
    assert os.path.basename(r["text_path"]) == "scan.text.md" and "/archive/" in r["text_path"]
    r2 = json.loads(set_page_text(r["text_path"], page=1, text="Aanslag 2025", state="scan"))
    assert r2["unreadable"] == [2] and r2["text_path"] != r["text_path"]
    r3 = json.loads(set_page_text(r2["text_path"], record_id="th-7c21e4", source_path="30-Tax/2025/2025-03-12_aanslag_th-7c21e4.pdf"))
    name, data = casa_handoff.capture(r3["text_path"])
    assert name == "2025-03-12_aanslag_th-7c21e4.text.md" and parse(data.decode()).header["id"] == "th-7c21e4"


def test_page_image_needs_only_the_pdf(handoff):
    out = page_image(put(handoff, "scan.pdf", scan_pdf(pages=1)), 1)
    assert len(out) == 1 and out[0].data.startswith(b"\x89PNG")


def test_page_image_with_a_zero_unit(handoff):
    pdf = raw_pdf([(400, 400, 0, "BT /F 12 Tf 20 340 Td (Visible line) Tj ET")], page="/UserUnit 0")
    out = page_image(put(handoff, "zero.pdf", pdf), 1)
    assert len(out) == 1 and out[0].data.startswith(b"\x89PNG")


def test_page_image_with_the_text_copy(handoff):
    pdf = put(handoff, "scan.pdf", scan_pdf(pages=1))
    out = page_image(pdf, 1, json.loads(pdf_to_text(pdf, "th-1", "x.pdf"))["text_path"])
    assert len(out) == 2 and "[p.1 | unreadable]" in out[1]


def test_a_path_outside_the_handoff_folder_is_refused(handoff, tmp_path):
    stray = tmp_path / "stray.pdf"; stray.write_bytes(text_pdf(["a"]))
    with pytest.raises(ToolError): pdf_to_text(str(stray), "th-1", "x.pdf")


def test_a_bad_pdf_gives_one_sentence(handoff):                 # Review Focus 3
    with pytest.raises(ToolError) as e: pdf_to_text(put(handoff, "x.pdf", b"hello"), "th-1", "x.pdf")
    assert "not a PDF" in str(e.value) and "Traceback" not in str(e.value)


def test_set_page_text_wants_one_of_two_shapes(handoff):
    path = json.loads(pdf_to_text(put(handoff, "scan.pdf", scan_pdf(pages=1)), "th-1", "x.pdf"))["text_path"]
    with pytest.raises(ToolError) as e: set_page_text(path, page=1)
    assert "record_id" in str(e.value) and "state" in str(e.value)


def test_check_tells_cards_from_indexes():
    assert json.loads(check(card(), "2026-06-30_share-purchase-agreement_th-91be07.md")) == {"kind": "card", "problems": [], "warnings": []}
    assert json.loads(check(index_with(rows=2)))["kind"] == "index"
    with pytest.raises(ToolError): check("123")


NAME = "2026-06-30_share-purchase-agreement_th-91be07.md"


@pytest.mark.parametrize("damage", [
    lambda text: "# Share Purchase Agreement\n\n" + text,       # a title line above the header
    lambda text: text.replace("```yaml", "``` yaml", 1),         # the fence no longer exact
    lambda text: text.replace("```yaml\n", "", 1),               # the fence gone
], ids=["title-above", "fence-with-a-space", "no-fence"])
def test_check_with_a_file_name_checks_a_card_as_a_card(damage):
    r = json.loads(check(damage(card()), NAME))
    assert r["kind"] == "card" and [p["code"] for p in r["problems"]] == ["no_header"]


@pytest.mark.parametrize("name", ["INDEX.md", "50-Contracts/INDEX.md", "30-Tax\\2025\\INDEX.md"])
def test_check_with_the_file_name_of_an_index_checks_an_index(name):
    r = json.loads(check(index_with(rows=2), name))
    assert r == {"kind": "index", "problems": [], "warnings": []}
    broken = json.loads(check(index_with(rows=2).replace("# 50-Contracts", "50-Contracts", 1), name))
    assert broken["kind"] == "index" and [p["code"] for p in broken["problems"]] == ["no_title"]


def test_a_card_is_not_taken_for_an_index_by_a_name_that_only_ends_alike():
    r = json.loads(check(card(), "2026-06-30_INDEX.md"))
    assert r["kind"] == "card" and [p["code"] for p in r["problems"]] == ["bad_name"]


def test_check_without_a_file_name_goes_by_the_first_line():
    assert json.loads(check("# Share Purchase Agreement\n\n" + card()))["kind"] == "index"
    assert json.loads(check(card()))["kind"] == "card"
    with pytest.raises(ToolError): check(card().replace("```yaml", "``` yaml", 1))


def test_check_reads_past_a_byte_order_mark():
    r = json.loads(check("\ufeff" + card()))
    assert r["kind"] == "card" and [p["code"] for p in r["problems"]] == ["bom"]
    assert json.loads(check("\ufeff" + index_with(rows=2)))["kind"] == "index"


def test_check_reports_duplicates_shapes_and_paths_through_the_tool():
    text = card().replace('status: "final"\n', 'status: "withdrawn"\nstatus: "final"\n')
    text = text.replace('parties:\n  - "Test Holding B.V."\n  - "Buyer Ltd"', 'parties: "Buyer Ltd"')
    text = text.replace('    path: "50-Contracts/_records/', '    typo: "50-Contracts/_records/')
    r = json.loads(check(text, NAME))
    assert [p["code"] for p in r["problems"]] == ["duplicate_key:status", "bad_shape:parties", "missing_field:files"]
    with pytest.raises(ToolError) as e: index_row(text)
    assert "duplicate_key:status" in one_sentence(str(e.value))


def test_no_source_file_holds_a_literal_byte_order_mark():
    # Invisible in an editor, and one that strips it turns startswith("") into "always".
    for path in sorted((ROOT / "server").glob("*.py")) + sorted((ROOT / "tests").glob("*.py")):
        assert "\ufeff" not in path.read_text(encoding="utf-8"), path.name


def test_index_row_tool_matches_the_library():
    assert archive_server.index_row(card()) == index.index_row(card())


# --- descriptions ---------------------------------------------------------------

def test_every_served_description_fits_what_the_client_shows():
    # Live check 2026-12-22: the client cut pdf_to_text's description at 2,048 characters, so an agent
    # never saw its second half. The source's indentation is not served either.
    served = {t.name: t.description for t in asyncio.run(archive_server.mcp.list_tools())}
    assert len(served) == 10
    for name, description in served.items():
        assert len(description) <= 2048, (name, len(description))
        assert "\n    " not in description, name
    assert served["pdf_to_text"] == inspect.getdoc(pdf_to_text)


def test_the_pdf_to_text_description_says_what_to_do_with_its_lists():
    text = " ".join(inspect.getdoc(pdf_to_text).split())
    for words in ("It has no OCR and never changes the PDF", "Look at each page in look_at with page_image",
                  "Each reason is a sentence that says what to check", "baseline-v1 explains each",
                  "Both lists are hints, not complete lists", "drawn into the page itself",
                  "The image is the authority, also on a page with text"):
        assert words in text, words


def _description(fn) -> str:
    return " ".join(inspect.getdoc(fn).split())


def test_the_set_page_text_description_says_what_scan_means():
    text = _description(set_page_text)
    assert '"scan": you read this page from its image' in text
    assert "never a machine's reading" in text


def test_the_index_row_description_takes_the_whole_card():
    assert "the whole card text" in _description(index_row)


def test_the_check_description_names_the_history_and_the_index_warnings():
    text = _description(check)
    for words in ("without its History", "indented", "a second separator line", "without its opening |"):
        assert words in text, words


def test_the_read_reference_description_names_the_dated_baseline_text():
    text = _description(read_reference)
    assert "what to do in an archive filed under an earlier text" in text
    assert "as_file" in text and "never type" in text


def test_read_reference_serves_an_optional_boolean_and_hands_over_the_baseline(handoff):
    tools = asyncio.run(archive_server.mcp.list_tools())
    schema = next(t.input_schema for t in tools if t.name == "read_reference")
    assert schema["required"] == ["name"]
    field = schema["properties"]["as_file"]
    assert field["type"] == "boolean" and field["default"] is False
    result = asyncio.run(archive_server.mcp.call_tool("read_reference", {"name": "baseline-v1", "as_file": True}))
    reply = json.loads(result.content[0].text)
    expected = (ROOT / "skills/archive/references/baseline-v1.md").read_bytes()
    assert casa_handoff.capture(reply["handoff_path"]) == ("baseline-v1.md", expected)


@pytest.mark.parametrize("value", ["true", "yes", 1, None])
def test_read_reference_refuses_a_non_boolean_without_publishing(value, handoff):
    with pytest.raises(ToolError) as caught:
        asyncio.run(archive_server.mcp.call_tool("read_reference", {"name": "baseline-v1", "as_file": value}))
    assert str(caught.value).removeprefix("Error executing tool read_reference: ") == (
        "Check the arguments: as_file must be true or false.")
    assert not list(handoff.iterdir())


def test_every_description_names_each_parameter():
    served = {t.name: t.description for t in asyncio.run(archive_server.mcp.list_tools())}
    for fn in (*TOOLS, archive_server.archives, archive_server.register_archive,
               archive_server.set_access, archive_server.change_keeper):
        description = served[fn.__name__]
        for param in inspect.signature(fn).parameters:
            assert param in description, f"{fn.__name__} does not mention {param}"


# --- pdf_to_text -----------------------------------------------------------------

def test_pdf_to_text_says_why_each_page_is_worth_a_look_and_lists_small_images(handoff):
    r = json.loads(pdf_to_text(put(handoff, "scan.pdf", scan_pdf(pages=2)), "th-1", "x.pdf"))
    assert r["look_at"] == [1, 2] and r["small_images"] == []
    assert r["why"] == [{"reason": "not read yet: read it from the image", "pages": [1, 2]},
                        {"reason": "an image over part of the page may hold words the text lacks", "pages": [1, 2]}]
    r = json.loads(pdf_to_text(put(handoff, "plain.pdf", text_pdf(["a"])), "th-1", "x.pdf"))
    assert r["look_at"] == [] and r["why"] == [] and r["small_images"] == []
    assert list(r) == ["text_path", "pages", "sha256", "bytes", "text_status", "look_at", "why", "small_images"]


def test_the_pdf_to_text_description_explains_why_and_small_images():
    text = " ".join(inspect.getdoc(pdf_to_text).split())
    for words in ("why", "small_images", "not read yet: read it from the image", "a logo", "a clipping with words",
                  "text is used as a stencil: check which words show"):
        assert words in text, words


def test_pdf_to_text_reports_the_original_and_dates_the_copy(handoff):
    data = text_pdf(["Huurovereenkomst", "Bijlage"])
    r = json.loads(pdf_to_text(put(handoff, "huur.pdf", data), "th-a1b2c3", "_inbox/huur.pdf"))
    assert r["bytes"] == len(data) and r["sha256"] == hashlib.sha256(data).hexdigest()
    assert r["pages"] == 2 and r["look_at"] == [] and r["text_status"] == "text-layer"
    _, text = casa_handoff.capture(r["text_path"])
    header = parse(text.decode()).header
    version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["version"]
    assert header["made"] == datetime.date.today().isoformat()
    assert header["converter"].startswith(f"casa-archive {version} ")
    assert header["source"] == "_inbox/huur.pdf" and header["id"] == "th-a1b2c3"


def test_a_pdf_that_fails_while_being_read_gives_one_sentence(handoff, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("code=2: object out of range\n  at page 3")
    monkeypatch.setattr(pdf_text, "convert", broken)
    with pytest.raises(ToolError) as e:
        pdf_to_text(put(handoff, "x.pdf", text_pdf(["a"])), "th-1", "x.pdf")
    assert str(e.value) == "This PDF could not be read: it looks damaged."


def test_a_page_image_that_fails_while_drawn_gives_one_sentence(handoff, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("code=2: cannot draw")
    monkeypatch.setattr(pdf_text, "render_page", broken)
    with pytest.raises(ToolError) as e:
        page_image(put(handoff, "x.pdf", text_pdf(["a"])), 1)
    assert str(e.value) == "This PDF could not be read: it looks damaged."


def test_a_missing_handoff_file_gives_one_sentence(handoff):
    with pytest.raises(ToolError) as e:
        pdf_to_text(str(handoff / "google-drive" / "nothing.pdf"), "th-1", "x.pdf")
    one_sentence(str(e.value))
    with pytest.raises(ToolError) as e:
        pdf_to_text("scan.pdf", "th-1", "x.pdf")
    one_sentence(str(e.value))


# --- page_image --------------------------------------------------------------------

def test_page_image_text_is_the_page_as_it_stands(handoff):
    pdf = put(handoff, "doc.pdf", text_pdf(["Eerste pagina", "Tweede pagina"]))
    path = json.loads(pdf_to_text(pdf, "th-1", "doc.pdf"))["text_path"]
    out = page_image(pdf, 2, path)
    assert out[1] == "[p.2]\n\nTweede pagina"


def test_page_image_of_a_page_the_text_copy_lacks_is_refused(handoff):
    two = put(handoff, "two.pdf", text_pdf(["a", "b"]))
    one = json.loads(pdf_to_text(put(handoff, "one.pdf", text_pdf(["a"])), "th-1", "one.pdf"))["text_path"]
    with pytest.raises(ToolError) as e:
        page_image(two, 2, one)
    assert "1 page" in one_sentence(str(e.value))


def test_page_image_of_a_page_the_pdf_lacks_is_refused(handoff):
    with pytest.raises(ToolError) as e:
        page_image(put(handoff, "one.pdf", text_pdf(["a"])), 4)
    assert "no page 4" in one_sentence(str(e.value))


def test_page_image_is_served_as_image_then_text(handoff):
    pdf = put(handoff, "scan.pdf", scan_pdf(pages=1))
    path = json.loads(pdf_to_text(pdf, "th-1", "x.pdf"))["text_path"]
    content = asyncio.run(archive_server.mcp.call_tool(
        "page_image", {"pdf_path": pdf, "page": 1, "text_path": path})).content
    assert [c.type for c in content] == ["image", "text"]
    assert content[0].mime_type == "image/png"


def test_page_image_shows_half_a_page_with_part(handoff):
    pdf = put(handoff, "doc.pdf", text_pdf(["Eerste pagina"]))
    path = json.loads(pdf_to_text(pdf, "th-1", "doc.pdf"))["text_path"]
    whole, top = page_image(pdf, 1), page_image(pdf, 1, path, part="top")
    assert top[1] == "[p.1]\n\nEerste pagina"
    assert top[0].data != whole[0].data and top[0].data.startswith(b"\x89PNG")


@pytest.mark.parametrize("part", ["middle", "TOP", ""])
def test_page_image_refuses_any_other_part_with_a_sentence(handoff, part):
    with pytest.raises(ToolError) as e:
        page_image(put(handoff, "doc.pdf", text_pdf(["a"])), 1, part=part)
    assert one_sentence(str(e.value)) == 'Part must be "top" or "bottom", or left out for the whole page.'


def test_page_image_serves_the_image_under_the_type_it_has(handoff):
    pdf = put(handoff, "noise.pdf", noise_pdf())
    content = asyncio.run(archive_server.mcp.call_tool("page_image", {"pdf_path": pdf, "page": 1})).content
    assert content[0].mime_type == "image/jpeg"
    assert len(base64.b64decode(content[0].data)) <= 3_500_000


# --- set_page_text -----------------------------------------------------------------

@pytest.fixture
def copy_path(handoff):
    pdf = put(handoff, "scan.pdf", scan_pdf(pages=2))
    return json.loads(pdf_to_text(pdf, "th-1", "_inbox/scan.pdf"))["text_path"]


@pytest.mark.parametrize("tool, arguments", [
    ("read_reference", {"name": "{}"}),
    ("pdf_to_text", {"handoff_path": "x", "record_id": "th-1", "source_path": "[]"}),
    ("page_image", {"pdf_path": "x", "page": 1, "text_path": "null"}),
    ("set_page_text", {"text_path": "x", "page": 1, "text": '["a"]', "state": "scan"}),
    ("check", {"text": "x", "file_name": "{}"}),
    ("index_row", {"card": "[]"}),
])
def test_tool_validation_preserves_json_looking_text(tool, arguments):
    metadata = archive_server.mcp._tool_manager.get_tool(tool).fn_metadata
    validated = metadata.validate_arguments(arguments)
    for key, value in arguments.items():
        assert validated[key] == value


@pytest.mark.parametrize("text", ['["a"]', "null"])
def test_mcp_saves_json_looking_page_text_verbatim(copy_path, text):
    result = asyncio.run(archive_server.mcp.call_tool(
        "set_page_text", {"text_path": copy_path, "page": 1, "text": text, "state": "scan"}))
    path = json.loads(result.content[0].text)["text_path"]
    _, data = casa_handoff.capture(path)
    assert parse(data.decode()).pages[0].body == text


def test_a_page_edit_keeps_the_file_name(copy_path):
    r = json.loads(set_page_text(copy_path, page=2, text="", state="unreadable"))
    assert os.path.basename(r["text_path"]) == "scan.text.md"
    assert r["text_status"] == "partial" and r["unreadable"] == [1, 2]


def test_set_page_text_names_the_three_states(copy_path):
    with pytest.raises(ToolError) as e:
        set_page_text(copy_path, page=1, text="x", state="ocr")
    message = one_sentence(str(e.value))
    assert all(s in message for s in ("text", "scan", "unreadable"))


def test_set_page_text_gives_the_page_count(copy_path):
    with pytest.raises(ToolError) as e:
        set_page_text(copy_path, page=3, text="x", state="scan")
    assert "2 pages" in one_sentence(str(e.value))


def test_a_blank_page_is_written_as_the_skill_says(handoff):
    pdf = put(handoff, "doc.pdf", text_pdf(["Voorzijde", "", "Slot"]))
    r = json.loads(pdf_to_text(pdf, "th-1", "_inbox/doc.pdf"))
    assert r["text_status"] == "partial" and r["look_at"] == [2]
    r = json.loads(set_page_text(r["text_path"], page=2, text="(blank page)", state="scan"))
    assert r["text_status"] == "scan" and r["unreadable"] == []
    assert page_image(pdf, 2, r["text_path"])[1] == "[p.2 | scan]\n\n(blank page)"


@pytest.mark.parametrize("args", [
    {},
    {"record_id": "th-1"},
    {"page": 1, "text": "x", "state": "scan", "record_id": "th-1", "source_path": "a.pdf"},
    {"page": 1, "text": "x"},
])
def test_set_page_text_refuses_any_other_shape(copy_path, args):
    with pytest.raises(ToolError) as e:
        set_page_text(copy_path, **args)
    message = one_sentence(str(e.value))
    assert "record_id" in message and "source_path" in message and "page" in message


def test_a_file_that_is_not_a_text_copy_is_refused(handoff):
    for data in (b"just some notes\n", b"\xff\xfe\x00binary"):
        path = put(handoff, "notes.md", data)
        with pytest.raises(ToolError) as e:
            set_page_text(path, page=1, text="x", state="scan")
        assert "text copy" in one_sentence(str(e.value))


# --- check / index_row -----------------------------------------------------------

def test_check_lists_findings_as_code_and_message():
    r = json.loads(check(card(status="drafty"), "2026-06-30_share-purchase-agreement_th-91be07.md"))
    assert r["kind"] == "card" and r["problems"]
    assert all(set(p) == {"code", "message"} for p in r["problems"] + r["warnings"])


def test_check_refusal_is_one_sentence():
    with pytest.raises(ToolError) as e:
        check("just a note")
    one_sentence(str(e.value))


def test_check_reports_a_stale_index_count_as_a_warning():      # ruling R10
    r = json.loads(check(index_with(rows=3).replace("3 records", "2 records")))
    assert r["problems"] == [] and [w["code"] for w in r["warnings"]] == ["count_mismatch"]


def test_index_row_of_a_broken_card_is_one_sentence():
    with pytest.raises(ToolError) as e:
        index_row("not a card")
    one_sentence(str(e.value))


# --- over stdio ---------------------------------------------------------------------

def _damaged_pdf() -> bytes:
    """A PDF that opens but whose page content is broken (MuPDF complains)."""
    good = text_pdf(["Damaged"])
    mid = len(good) // 2
    return good[:mid] + b"xx" + good[mid + 40:]


def _stdio(*calls):
    from mcp.types import LATEST_PROTOCOL_VERSION
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": LATEST_PROTOCOL_VERSION, "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        *calls,
    ]
    env = {**os.environ, "PYTHONPATH": str(ROOT / "server" / "vendor")}
    proc = subprocess.Popen([sys.executable, str(ROOT / "server" / "archive_server.py")],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=env)
    replies = {}
    try:
        for request in requests:
            proc.stdin.write((json.dumps(request) + "\n").encode())
            proc.stdin.flush()
            while "id" in request and request["id"] not in replies:
                line = proc.stdout.readline()
                assert line, proc.stderr.read().decode()
                message = json.loads(line)          # every stdout line is a protocol message
                assert message.get("jsonrpc") == "2.0"
                if "id" in message:
                    replies[message["id"]] = message
    finally:
        proc.stdin.close()
        proc.wait(timeout=20)
        rest = proc.stdout.read()
        proc.stdout.close()
        proc.stderr.close()
    assert rest == b"", rest
    return replies


def test_starting_the_real_server_and_listing_tools_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    replies = _stdio(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "archives", "arguments": {"as_role": "resident:assistant"}}},
    )
    assert len(replies[2]["result"]["tools"]) == 10
    assert json.loads(replies[3]["result"]["content"][0]["text"])["state"] == "0"
    assert list(tmp_path.iterdir()) == []


def test_over_stdio_errors_are_tool_errors_and_stdout_is_only_protocol(handoff):
    not_pdf = put(handoff, "x.pdf", b"%PDF-1.4\nnot really")
    damaged = put(handoff, "d.pdf", _damaged_pdf())
    replies = _stdio(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "pdf_to_text",
            "arguments": {"handoff_path": not_pdf, "record_id": "th-1", "source_path": "x.pdf"}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "pdf_to_text",
            "arguments": {"handoff_path": damaged, "record_id": "th-2", "source_path": "d.pdf"}}},
    )
    refused = replies[2]["result"]
    assert refused["isError"] is True
    # The SDK puts "Error executing tool <name>: " before a tool's own sentence.
    assert refused["content"][0]["text"] == "Error executing tool pdf_to_text: This file is not a PDF."
    read = replies[3]["result"]
    assert read.get("isError") is not True
    assert json.loads(read["content"][0]["text"])["pages"] == 1


# --- the register through the SDK ------------------------------------------------

ARCHIVE = "Test Holding BV"
CALLER = {"as_role": "resident:assistant"}
ADD = dict(CALLER, name=ARCHIVE, storage="drive", root_id="root-1",
           place="Administration/Test Holding BV", prefix="th", holds="Company papers of Test Holding BV",
           keeper_role="specialist:law", keeper_name="Sam")
ACCESS = dict(CALLER, role="specialist:finance", name="Alex")
CHANGE = dict(keeper_role="specialist:finance", keeper_name="Alex", archive=ARCHIVE)


def served(tool, args):
    result = asyncio.run(archive_server.mcp.call_tool(tool, args))
    return json.loads(result.content[0].text)


def refusal(tool, args) -> str:
    with pytest.raises(ToolError) as caught:
        asyncio.run(archive_server.mcp.call_tool(tool, args))
    prefix = f"Error executing tool {tool}: "
    message = str(caught.value)
    assert message.startswith(prefix)
    sentence = one_sentence(message[len(prefix):])
    assert "validation" not in sentence.lower()
    return sentence


@pytest.fixture
def data_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    return tmp_path


@pytest.fixture
def initial(data_folder):
    start = served("register_archive", dict(ADD, state="0"))
    assert start["started"] and not start["added"] and START_WORDS in one_sentence(start["note"])
    assert served("archives", CALLER)["archives"] == []
    return start["state"]


@pytest.fixture
def listed(initial):
    added = served("register_archive", dict(ADD, state=initial))
    assert added["added"] and added["archive"]["name"] == ARCHIVE
    assert '"check"' not in json.dumps(added)
    listing = served("archives", CALLER)
    assert [a["name"] for a in listing["archives"]] == [ARCHIVE]
    return listing["state"]


def test_served_register_round_from_zero_through_change_keeper(listed):
    answer = served("set_access", dict(ACCESS, give=[ARCHIVE], state=listed))
    assert answer["agent"]["archives"] == [ARCHIVE]
    change = served("change_keeper", dict(CHANGE, state=answer["state"]))
    assert change["changed"] == [ARCHIVE] and change["first"]
    view = served("archives", {"as_role": ACCESS["role"]})
    assert view["archives"][0]["yours"] == "keeper"
    assert '"check"' not in json.dumps([answer, change, view])


def test_served_stale_and_keeper_fixed(initial, listed):
    assert WORDS["stale"] in refusal("register_archive", dict(ADD, state=initial)).lower()
    other = dict(ADD, state=listed, keeper_role=ACCESS["role"], keeper_name=ACCESS["name"])
    assert WORDS["keeper_fixed"] in refusal("register_archive", other).lower()


def test_served_no_register(monkeypatch):
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA", raising=False)
    assert WORDS["no_register"] in refusal("register_archive", dict(ADD, state="0")).lower()


@pytest.mark.parametrize("tool,args", [
    ("register_archive", ADD), ("set_access", ACCESS), ("change_keeper", CHANGE),
])
@pytest.mark.parametrize("state", [7, 0, 1.5])
def test_numeric_state_is_refused_before_any_write(data_folder, tool, args, state):
    message = refusal(tool, dict(args, state=state)).lower()
    assert "state" in message and "text" in message
    assert list(data_folder.iterdir()) == []


@pytest.mark.parametrize("field,value", [
    ("give", ARCHIVE), ("give", '["all"]'),
    ("take", ARCHIVE), ("take", '["Test Holding BV"]'), ("take", "null"),
    ("give", [7]), ("take", [None]),
])
def test_give_and_take_require_lists_of_names(data_folder, listed, field, value):
    names = [ARCHIVE] if field == "take" else []
    answer = served("set_access", dict(ACCESS, state=listed, give=names))
    path = data_folder / "register.json"
    before = path.read_bytes()
    message = refusal("set_access", dict(ACCESS, state=answer["state"], **{field: value})).lower()
    assert field in message and "list" in message and "name" in message
    assert path.read_bytes() == before
    assert served("archives", {"as_role": ACCESS["role"]})["you"]["archives"] == names


@pytest.mark.parametrize("args,expected", [({"give": [ARCHIVE]}, [ARCHIVE]), ({"give": ["all"]}, "all"), ({"give": ["All"]}, "all"), ({}, [])])
def test_give_by_name_all_or_omitted(listed, args, expected):
    answer = served("set_access", dict(ACCESS, state=listed, **args))
    assert answer["agent"]["archives"] == expected
    you = served("archives", {"as_role": ACCESS["role"]})["you"]
    assert you["answered"] and you["archives"] == expected


def test_json_looking_name_and_place_stay_text(initial):
    served("register_archive", dict(ADD, name="[]", place="null", state=initial))
    entry = served("archives", CALLER)["archives"][0]
    assert entry["name"] == "[]" and entry["place"] == "null"


@pytest.mark.parametrize("tool,args,missing", [("set_access", ACCESS, "state"), ("check", {}, "text")])
def test_missing_required_argument(data_folder, tool, args, missing):
    message = refusal(tool, args).lower()
    assert missing in message and "missing" in message
    assert list(data_folder.iterdir()) == []


def test_change_keeper_refuses_an_undeclared_argument(data_folder):
    message = refusal("change_keeper", dict(CHANGE, state="0", extra_field=True))
    assert "extra_field" in message
    assert list(data_folder.iterdir()) == []


def test_validation_names_each_problem_in_one_sentence():
    message = refusal("page_image", {"page": [], "extra_field": True}).lower()
    assert "pdf_path" in message and "missing" in message
    assert "page" in message and "integer" in message
    assert "extra_field" in message and "unexpected" in message


def test_unexpected_register_exception_is_not_sent_raw(data_folder, monkeypatch):
    import register

    def broken(*args, **kwargs):
        raise RuntimeError("private detail\nsecond line")

    monkeypatch.setattr(register, "archives", broken)
    message = refusal("archives", CALLER)
    assert "private" not in message and "second line" not in message and "try again" in message


def _damaged_registers():
    archive = dict(ADD, status="active", added="2026-12-21", keeper_since="2026-12-21")
    del archive["as_role"]
    agent = dict(role=ADD["keeper_role"], name="Sam", archives="all")
    valid = dict(register=1, generation="k3f9", revision=1, access_revision=1,
                 archives=[archive], agents=[agent], changes=[])

    def case(label, **fields):
        return pytest.param(checked_bytes({**valid, **fields}), id=label)

    for key, wrong in dict(register=True, generation=1, revision=True, access_revision=False,
                           archives={}, agents={}, changes={}).items():
        yield pytest.param(checked_bytes({k: v for k, v in valid.items() if k != key}),
                           id=f"missing-{key}")
        yield case(f"wrong-{key}", **{key: wrong})
    yield case("bad-generation", generation="")
    yield case("padded-generation", generation=" k3f9")
    yield case("negative-revision", revision=-1)
    yield case("negative-access", access_revision=-1)
    for key in ("archives", "agents", "changes"):
        yield case(f"null-{key}", **{key: [None]})
    for group, entry, bad, optional in [
        ("archives", archive, dict(name=[1, " ", "a" * 61, " All "], storage=["local"],
                                   root_id=[1, " "], prefix=[1, "A", "1a", "a" * 9, "a-"],
                                   keeper_role=[1, " ", "r" * 61], keeper_name=[1, "", "n" * 41],
                                   status=["paused"], place=[None], holds=[None], added=[None], keeper_since=[None]), []),
        ("agents", agent, dict(role=[1, " ", "r" * 61], name=[1, "", "n" * 41],
                               archives=["ALL", None, [ARCHIVE, 1], [ARCHIVE, "Unknown"], []]), ["set"]),
    ]:
        for key in sorted(entry.keys() - set(optional)):
            missing = entry.copy()
            del missing[key]
            yield case(f"{group}-missing-{key}", **{group: [missing]})
        for key in optional:
            yield case(f"{group}-wrong-{key}", **{group: [dict(entry, **{key: None})]})
        for key, values in bad.items():
            for value in values:
                yield case(f"{group}-{key}-{value!r}", **{group: [dict(entry, **{key: value})]})

    other = dict(archive, name="Other", prefix="ot", root_id="root-2",
                 keeper_role=ACCESS["role"], keeper_name=ACCESS["name"])
    agents = [agent, dict(role=ACCESS["role"], name=ACCESS["name"], archives="all")]
    yield case("empty-positive-revision", archives=[])
    yield case("nonempty-zero-revision", revision=0)
    yield case("revision-below-count", archives=[archive, other], agents=agents)
    yield case("same-folder", revision=2, archives=[archive, dict(other, root_id=archive["root_id"])], agents=agents)
    yield case("same-name", revision=2, archives=[archive, dict(other, name=f" {ARCHIVE} ", status="retired")], agents=agents)
    yield case("same-prefix", revision=2, archives=[archive, dict(other, prefix="th")], agents=agents)
    yield case("same-role", agents=[agent, agent])
    yield case("long-agent-role", agents=[agent, dict(agent, role="r" * 61)])
    yield case("long-keeper-role", archives=[dict(archive, keeper_role="r" * 61)],
               agents=[dict(agent, role="r" * 61)])
    yield case("missing-keeper", agents=[])
    raw = checked_bytes(valid).decode()
    yield pytest.param((raw[:-1] + ', "archives": []}').encode(), id="duplicate-key")
    yield pytest.param((raw[:-1] + ', "extra": {"x":1,"x":2}}').encode(), id="nested-duplicate")
    yield pytest.param(raw.replace('"register": 1', '"register": 2, "register": 1').encode(),
                       id="duplicate-version")


@pytest.mark.parametrize("raw", list(_damaged_registers()))
def test_damaged_register_refuses_every_tool(data_folder, raw):
    path = data_folder / "register.json"
    assert_unreadable(path, raw, "k3f9-1-1")


def assert_unreadable(path, raw, old_state):
    path.write_bytes(raw)
    view = served("archives", CALLER)
    assert view["register"] == "unreadable" and "state" not in view
    assert not view["archives"] and not view["agents"]
    assert WORDS["unreadable"] in view["next"][0]
    assert path.read_bytes() == raw
    for tool, args in [("register_archive", dict(ADD, place="Moved")),
                       ("set_access", ACCESS), ("change_keeper", CHANGE)]:
        for state in (old_state, "0"):
            assert refusal(tool, dict(args, state=state)) == (
                "The register cannot be read, so tell the operator and try again later.")
            assert path.read_bytes() == raw


@pytest.mark.parametrize("old,new", [
    (b"0.12345678901234564", b"0.12345678901234563"),
    (b"\n", b"\r\n"),
    (b'"a": 1,\n  "b": 2', b'"b": 2,\n  "a": 1'),
    ("é".encode(), b"\\u00e9"),
], ids=["decimal", "whitespace", "key-order", "escape"])
def test_equivalent_json_edits_are_unreadable(data_folder, listed, old, new):
    path = data_folder / "register.json"
    data = json.loads(path.read_bytes())
    del data["check"]
    data["later"] = dict(a=1, b=2, number=0.12345678901234564, text="é")
    path.write_bytes(checked_bytes(data))
    state = served("set_access", dict(ACCESS, give=[ARCHIVE], state=listed))["state"]
    original = path.read_bytes()
    edited = original.replace(old, new, 1)
    assert edited != original and json.loads(edited) == json.loads(original)
    assert_unreadable(path, edited, state)


def test_null_archive_over_stdio_is_unreadable(data_folder, listed):
    path = data_folder / "register.json"
    data = json.loads(path.read_bytes())
    del data["check"]
    raw = checked_bytes(dict(data, archives=[None]))
    path.write_bytes(raw)
    replies = _stdio({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                      "params": {"name": "archives", "arguments": CALLER}})
    view = json.loads(replies[2]["result"]["content"][0]["text"])
    assert view["register"] == "unreadable"
    assert path.read_bytes() == raw


def test_change_keeper_approval_description_and_immediate_call_over_stdio(data_folder, listed):
    replies = _stdio(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "change_keeper", "arguments": dict(CHANGE, state=listed)}},
    )
    assert json.loads(replies[3]["result"]["content"][0]["text"])["changed"] == [ARCHIVE]
    assert served("archives", {"as_role": ACCESS["role"]})["archives"][0]["yours"] == "keeper"
    description = next(t["description"] for t in replies[2]["result"]["tools"] if t["name"] == "change_keeper")
    assert " ".join(description.split()).startswith(
        "Hand archives to a new keeper, only on the operator's word. On Casa this works only in a chat "
        "with the operator: the first call posts an approval card and tells you to wait; once approved, "
        "make the same call again with exactly the same arguments. Elsewhere there is no card and the call "
        "takes effect at once, so call it only after the operator has said yes to this change. Arguments:")


@pytest.mark.parametrize("damage", [
    "zero-alone", "zero", "negative", "boolean", "duplicate-version", "negative-null",
    "zero-null", "zero-shared-folder", "empty-list", "place", "holds", "added", "keeper_since",
    "keeper-name", "one-byte", "missing-check", "non-text-check", "1e400", "0.1234567890123456789012345",
    "NaN", "Infinity", "-Infinity", "newer-duplicate", "newer-NaN", "newer-Infinity", "newer--Infinity",
])
def test_review_files_over_stdio_and_sdk(data_folder, initial, damage):
    path = data_folder / "register.json"
    if damage == "empty-list":
        initial = served("set_access", dict(CALLER, role=ADD["keeper_role"], name="Sam",
                                            give=["all"], state=initial))["state"]
        assert served("archives", CALLER)["register"] == "empty"
    served("register_archive", dict(ADD, state=initial))
    listed = served("archives", CALLER)["state"]
    if damage == "zero-shared-folder":
        served("register_archive", dict(ADD, state=listed, name="Other", prefix="ot", root_id="root-2",
                                        keeper_role=ACCESS["role"], keeper_name="Alex"))
        listed = served("archives", CALLER)["state"]
    raw = path.read_bytes()
    data = json.loads(raw)
    if damage == "zero-alone":
        raw = b'{"register":0}'
    elif damage == "duplicate-version":
        raw = raw[:-1] + b', "register":0}'
    elif damage == "one-byte":
        raw = raw.replace(b"Company", b"company", 1)
    elif damage == "newer-duplicate":
        raw = b'{"register":2,"extra":{"x":1,"x":2}}'
    elif damage.startswith("newer-"):
        raw = ('{"register":2,"future":' + damage.removeprefix("newer-") + '}').encode()
    else:
        if damage in ("zero", "negative", "boolean"):
            data["register"] = {"zero": 0, "negative": -1, "boolean": True}[damage]
        elif damage in ("negative-null", "zero-null"):
            data.update(register=-1 if damage == "negative-null" else 0, archives=[None])
        elif damage == "zero-shared-folder":
            data["register"] = 0
            data["archives"][1]["root_id"] = ADD["root_id"]
        elif damage == "empty-list":
            data["archives"] = []
        elif damage in ("place", "holds", "added", "keeper_since"):
            del data["archives"][0][damage]
        elif damage == "keeper-name":
            data["archives"][0]["keeper_name"] = "Pat"
        elif damage == "missing-check":
            del data["check"]
        elif damage == "non-text-check":
            data["check"] = 123
        else:
            data["future"] = "NUMBER"
        raw = json.dumps(data).replace('"NUMBER"', damage).encode()
    path.write_bytes(raw)
    replies = _stdio({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                      "params": {"name": "archives", "arguments": CALLER}})
    view = json.loads(replies[2]["result"]["content"][0]["text"])
    assert view["register"] == "unreadable"
    assert path.read_bytes() == raw
    assert_unreadable(path, raw, listed)
