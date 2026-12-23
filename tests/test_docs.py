"""The skill's text, held to the code it describes.

The skill and its references are what an agent reads; these tests keep the
worked examples valid and the stated names, values and limits equal to the
ones the tools enforce.
"""
import asyncio
import hashlib
import re
from pathlib import Path

import json

import pytest
import yaml
from mcp.server.mcpserver.exceptions import ToolError

import archive_server
import index
import references
import textcopy
import vocab
from cards import check_card
from fixtures import SHA256, card, index_with, raw_pdf
from index import check_index
from pdf_text import convert

_SKILL = Path(__file__).resolve().parent.parent / "skills" / "archive"
CARD_NAME = "2026-06-30_share-purchase-agreement_th-91be07.md"
TOOLS = ("read_reference", "pdf_to_text", "page_image", "set_page_text", "check", "index_row")
REGISTER_TOOLS = ("archives", "register_archive", "set_access", "change_keeper")


def read(name: str) -> str:
    """A file of the skill, by its path under skills/archive."""
    return (_SKILL / name).read_text(encoding="utf-8")


def ref(name: str) -> str:
    """A reference file, as read_reference gives it."""
    return references.read(name)


def fenced(text: str, marker: str) -> str:
    """The content of the four-backtick fence that directly follows the line
    ``<!-- marker -->`` (a card holds a three-backtick fence of its own)."""
    lines = text.split("\n")
    at = lines.index(f"<!-- {marker} -->")
    assert lines[at + 1] == "````", f"a four-backtick fence must follow <!-- {marker} -->"
    end = lines.index("````", at + 2)
    return "\n".join(lines[at + 2:end]) + "\n"


# --- the brief's cases ---------------------------------------------------------

def test_size_limits():
    # The skill is read whole at the start of every task: detail goes to the references.
    assert len(read("SKILL.md").splitlines()) <= 120 and len(read("SKILL.md").encode()) <= 27_000
    assert len(ref("baseline-v1").splitlines()) <= 250

def test_the_worked_card_and_index_pass_the_check():
    assert check_card(fenced(ref("baseline-v1"), "card-example"), CARD_NAME) == []
    assert check_index(fenced(ref("baseline-v1"), "index-example")) == []

def test_baseline_lists_every_vocabulary_value():
    text = ref("baseline-v1")
    for value in vocab.TYPES | vocab.STATUSES | vocab.ROLES | vocab.RETENTION | vocab.TEXT_STATUSES:
        assert f"`{value}`" in text

def test_skill_points_at_every_reference_and_tool():
    text = read("SKILL.md")
    for name in references.NAMES: assert name in text
    for tool in TOOLS + REGISTER_TOOLS: assert tool in text

def test_no_agent_is_named_and_no_removed_machinery_returns():
    everything = read("SKILL.md") + "".join(ref(n) for n in references.NAMES)
    for word in ("Ellen", "lawyer", "unconfirmed:", "ocr-checked", "confirm |", "| printed"): assert word not in everything

def test_the_guide_template_declares_the_baseline():
    assert ref("guide-template").splitlines()[2] == "Follows baseline: casa-archive v1"

def test_examples_are_fictional():
    assert "Test Holding B.V." in ref("baseline-v1")


# --- the examples and the code agree -------------------------------------------

def test_the_worked_index_row_is_the_worked_cards_row():
    worked = fenced(ref("baseline-v1"), "card-example")
    assert index.index_row(worked) in fenced(ref("baseline-v1"), "index-example").splitlines()

def test_the_worked_card_is_the_fixture_card_in_substance():
    # Same id, date, title, type, status, parties and original file name.
    assert index.index_row(fenced(ref("baseline-v1"), "card-example")) == index.index_row(card())

def _levels(found):
    return [(f.level, f.code) for f in found]

def _one_edit(text: str, old_text: str, new_text: str) -> str:
    """Drive's edit_text_file: old_text has to be in the file exactly once."""
    assert text.count(old_text) == 1
    return text.replace(old_text, new_text)

def test_a_filing_is_one_index_edit_and_leaves_no_problem():      # ruling R10
    # As the baseline says: the new row goes after the table's last row, the
    # generated line is left for tidy-up, and check only warns about the count.
    worked = fenced(ref("baseline-v1"), "index-example")
    last = index.index_row(fenced(ref("baseline-v1"), "card-example"))
    new = index.index_row(card(id="th-77d210", date="2026-09-01", title="Amendment agreement"))
    assert _levels(check_index(_one_edit(worked, last, last + "\n" + new))) == [("warning", "count_mismatch")]
    separator = "|---|---|---|---|---|---|---|"
    assert _levels(check_index(_one_edit(index_with(rows=0), separator, separator + "\n" + new))) == [
        ("warning", "count_mismatch")]

def _header(text: str) -> dict:
    return yaml.load(text.split("```yaml\n", 1)[1].split("\n```", 1)[0], Loader=yaml.BaseLoader)


def _differing(one: str, other: str) -> set:
    """The header fields two cards do not agree on."""
    a, b = _header(one), _header(other)
    return {field for field in a.keys() | b.keys() if a.get(field) != b.get(field)}


def test_a_document_that_completes_a_missing_card_keeps_one_card_and_one_row():
    # Through the tools, on the worked index: the lease its `missing` row waits for arrives.
    # While it waited, the card knew little: no date, no language, one of the two parties.
    worked = fenced(ref("baseline-v1"), "index-example")
    summary, history = card().split("## Summary\n\n")[1].split("## History\n\n")
    waiting = card(id="th-x261215a", title="Huurovereenkomst kantoor", language="unknown", date="unknown",
                   parties='\n  - "Test Holding B.V."', status="missing", files="[]", original_held_by="paper: office safe"
                   ).replace(summary, "A lease of the office, expected and not held.\n\nReading: not read; as the operator described it.\n\n")
    waiting_name = "2026-12-14_huurovereenkomst-kantoor_th-x261215a.md"      # no date: the name uses `filed`
    assert json.loads(archive_server.check(waiting, waiting_name)) == {"kind": "card", "problems": [], "warnings": []}
    worked_row = next(line for line in worked.splitlines() if line.startswith("| th-x261215a |"))
    old_row = archive_server.index_row(waiting)
    before = _one_edit(worked, worked_row, old_row)
    assert json.loads(archive_server.check(before, "INDEX.md")) == {"kind": "index", "problems": [], "warnings": []}

    # The card a filing of this document writes today (step 2 decides every field), under the id that stays.
    name = "2024-03-01_huurovereenkomst-kantoor_th-x261215a"
    files = ('\n  - role: "original"'
             f'\n    path: "50-Contracts/{name}.pdf"'
             '\n    format: "application/pdf"'
             '\n    bytes: "48213"'
             f'\n    sha256: "{SHA256}"'
             '\n  - role: "text"'
             f'\n    path: "50-Contracts/_records/{name}.text.md"'
             '\n    text_status: "scan"')
    known = dict(id="th-x261215a", title="Huurovereenkomst kantoor", title_en="Office lease", language="nl", date="2024-03-01",
                 parties='\n  - "Test Holding B.V."\n  - "Landlord B.V."', files=files)
    today = card(**known, filed="2026-12-16", status_as_of="2026-12-16").replace(history, "- 2026-12-16 | keeper | file | filed from _inbox\n")

    # The rule: all of that card, with the old card's `filed` date and its History, which gains one line.
    arrived = "- 2026-12-16 | keeper | file | the document arrived: filed from _inbox, card completed\n"
    completed = (today.split("## History\n\n")[0].replace('filed: "2026-12-16"', 'filed: "2026-12-14"')
                 + "## History\n\n" + waiting.split("## History\n\n")[1] + arrived)
    assert _differing(completed, today) == {"filed"}                          # every other field as a new filing gives it
    assert _header(completed)["id"] == _header(waiting)["id"] and _header(completed)["filed"] == _header(waiting)["filed"]
    assert "unknown" not in _header(completed).values() and "missing" not in _header(completed).values()
    assert completed.split("## History\n\n")[0].split("```\n\n", 1)[1] == today.split("## History\n\n")[0].split("```\n\n", 1)[1]
    assert completed.split("## History\n\n")[1] == waiting.split("## History\n\n")[1] + arrived
    assert json.loads(archive_server.check(completed, f"{name}.md")) == {"kind": "card", "problems": [], "warnings": []}
    assert [p["code"] for p in json.loads(archive_server.check(completed, waiting_name))["problems"]] == ["name_mismatch"]

    # A list of fields to change is not that rule: with the status, the files, the title and the date changed and
    # the language left as it was, `check` has nothing to report, and the card still does not say what a new one would.
    listed = card(**{**known, "language": "unknown", "title_en": None, "parties": '\n  - "Test Holding B.V."'})
    assert json.loads(archive_server.check(listed, f"{name}.md"))["problems"] == []
    assert _differing(listed, today) >= {"language", "title_en", "parties"}

    new_row = archive_server.index_row(completed)
    assert new_row == archive_server.index_row(today)
    assert new_row.startswith("| th-x261215a | 2024-03-01 | Huurovereenkomst kantoor (Office lease) |")
    assert new_row.endswith(f"| final | Test Holding B.V.; Landlord B.V. | {name}.pdf |")
    replaced = _one_edit(before, old_row, new_row)                            # in place of the old row: nothing to report
    assert json.loads(archive_server.check(replaced, "INDEX.md")) == {"kind": "index", "problems": [], "warnings": []}
    last = index.index_row(fenced(ref("baseline-v1"), "card-example"))
    added = json.loads(archive_server.check(_one_edit(before, last, last + "\n" + new_row), "INDEX.md"))
    assert [p["code"] for p in added["problems"]] == ["duplicate_id:th-x261215a"]   # added like a new filing: the id twice


def test_the_skill_says_how_a_missing_card_is_completed():
    lines = read("SKILL.md").splitlines()
    at = {key: next(n for n, line in enumerate(lines) if key in line) for key in (
        "**Look before you file.**", "- **Card.**", "**Index row.**", "**If it completes a `missing` card.**", "5. **Tell the operator")}
    look, bullet = lines[at["**Look before you file.**"]], lines[at["**If it completes a `missing` card.**"]]
    assert at["**Index row.**"] < at["**If it completes a `missing` card.**"] < at["5. **Tell the operator"]   # in step 4
    for earlier in (look, lines[at["- **Card.**"]], lines[at["**Index row.**"]]):     # each points forward to it
        assert '"If it completes a `missing` card"' in earlier, earlier[:40]
    assert "keep its id" in look
    # One rule, not a list of fields: the card says what a card written for this document today would say,
    # and keeps its id, its `filed` date and its History.
    for words in ("no second card", "no second row", "filed new today", "every header field", "`# ` title line", "`Reading:`",
                  "its `id`, its `filed` date and its History, which gains one line",
                  "`edit_text_file`", "`etag`", "`check`", "`update_file`", "`index_row`",
                  "takes the place of its old one", "not a place after the last row"):
        assert words in bullet, words
    for field in ("`language`", "`original_held_by`", "`status_as_of`", "`parties`", "`date`"):
        assert field not in bullet, field                                              # a list invites the next omission
    baseline = ref("baseline-v1")
    indexes = baseline[baseline.index("## Indexes"):baseline.index("<!-- index-example -->")]
    assert "takes the place of its `missing` row" in indexes
    assert "stays when the document arrives" in baseline                                 # the id


def test_a_legacy_dump_listed_as_migrate_legacy_says_passes_the_check():
    # A spreadsheet original and its legacy text dump: no page-marked text on either entry.
    files = ('\n  - role: "original"'
             '\n    path: "10-Corporate/2026-01-15_cap-table_th-91be07.xlsx"'
             '\n    format: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"'
             '\n    bytes: "20480"'
             f'\n    sha256: "{SHA256}"'
             '\n    text_status: "none"'
             '\n  - role: "text"'
             '\n    path: "10-Corporate/_records/2026-01-15_cap-table_th-91be07.dump.md"'
             '\n    text_status: "none"')
    spreadsheet = card(date="2026-01-15", files=files)
    assert check_card(spreadsheet, "2026-01-15_cap-table_th-91be07.md") == []
    assert index.index_row(spreadsheet) == index.index_row(spreadsheet.replace(".dump.md", ".text.md"))

def test_baseline_states_the_names_and_limits_the_code_enforces():
    text = ref("baseline-v1")
    assert index.HEADER_ROW in text
    for limit in (vocab.INDEX_MAX_ROWS, vocab.INDEX_MAX_BYTES, vocab.CARD_WARN_BYTES):
        assert f"{limit:,}" in text
    for name in vocab.REQUIRED + textcopy.HEADER_KEYS + tuple(vocab.ACCESS):
        assert f"`{name}`" in text
    for marker in ("[p.N]", "[p.N | scan]", "[p.N | unreadable]"):
        assert f"`{marker}`" in text

def test_the_code_knows_the_shape_of_every_field_in_the_baseline_table():
    text = ref("baseline-v1")
    table = text[text.index("| Field | Needed |"):text.index("| Vocabulary | Values |")]
    rows = [row for row in table.splitlines()[2:] if row.startswith("|")]
    named = {name for row in rows for name in re.findall(r"`([a-z_]+)`", row.split("|")[1])}
    known = set(vocab.ONE_VALUE) | set(vocab.LIST_FIELDS) | {"files"}
    assert named and named <= known, named - known
    for name in known:
        assert f"`{name}`" in text, name
    check = text[text.index("## What `check` reports"):]
    for name in vocab.LIST_FIELDS + ("role", "path", "text_status"):
        assert f"`{name}`" in check, name
    for words in ("anchor or alias", "separator line directly under", "rows directly under that with no line between them",
                  "every row ending with `|` and holding seven cells"):
        assert words in check, words
    assert "starting and ending" not in check       # a row without its opening `|` is not reported
    # The text copy's `source` is not kept up to date after a move: the card's path is.
    assert "the original's path when the copy was filed; after a move, the card's path is the current one" in text

def test_the_skill_declares_its_name_and_when_to_use_it():
    lines = read("SKILL.md").splitlines()
    assert lines[0] == "---"
    front = yaml.safe_load("\n".join(lines[1:lines.index("---", 1)]))
    assert front["name"] == "archive" and front["description"].startswith("Use when")

def test_the_changelog_lists_the_first_version():
    assert "v1 — 2026-12-15 — first version" in ref("changelog")
    assert vocab.BASELINE in ref("changelog")


def test_a_local_kind_of_document_is_other_with_a_type_note():
    # The type list is closed: the texts an operator approves may not invite a value check refuses.
    assert [f.code for f in check_card(card(type="lease"))] == ["bad_value:type"]
    assert check_card(card(type="other", type_note="lease")) == []
    for name in ("guide-template", "define-archive"):
        text = ref(name)
        assert "`type_note`" in text and "`other`" in text, name
        assert "local document types" not in text.lower(), name
    assert "local types" not in ref("baseline-v1")


def test_an_empty_index_as_define_archive_describes_it_takes_the_first_row():
    separator = "|---|---|---|---|---|---|---|"
    assert f"`{separator}`" in ref("define-archive")
    empty = index_with(rows=0)
    assert check_index(empty) == [] and empty.count(separator) == 1


def test_placeholders_are_one_notation_and_each_file_says_what_it_means():
    # A part in curly brackets stands for a value. Angle brackets are refused by
    # Casa's install scan (tests/test_markers.py), so none may come back.
    readme = (_SKILL.parent.parent / "README.md").read_text(encoding="utf-8")
    texts = {"README.md": readme, "SKILL.md": read("SKILL.md"), **{n: ref(n) for n in references.NAMES}}
    for name, text in texts.items():
        assert not re.search(r"<[A-Za-z]", text), name
        if re.search(r"\{[^{}\n]+\}", text):
            assert "curly brackets" in text, f"{name} uses a placeholder without saying what it means"
            assert text.index("curly brackets") < text.index("{") + 400, name
    for name in ("SKILL.md", "baseline-v1", "guide-template", "readme-template"):
        assert "curly brackets" in texts[name], name
    assert "{date}_{slug}_{id}" in texts["SKILL.md"] and "{date}_{slug}_{id}" in texts["baseline-v1"]


def test_the_skill_says_how_to_write_a_blank_page_and_end_a_log_line():
    text = read("SKILL.md")
    assert "`(blank page)`" in text and "line break" in text


def test_every_text_says_a_section_has_one_records_folder_and_one_index():
    # Always: a year folder holds originals and other PDFs, and a section whose index is
    # full is split into two sections, never into year folders with their own.
    texts = {"SKILL.md": read("SKILL.md"), **{name: ref(name) for name in (
        "baseline-v1", "define-archive", "guide-template", "readme-template", "migrate-legacy")}}
    for name, text in texts.items():
        assert re.search(r"year folders?\b[^.\n]*\boriginals\b", text), name
        assert "one `INDEX.md`" in text, name
        for other_reading in ("its own INDEX.md and _records/", "whether the section was yearly from the start",
                              "split by year", "points to them"):
            assert other_reading not in text, name
        if name != "readme-template":                  # the page for people need not say how a section is split
            assert re.search(r"split into two( sections)?\b", text), name
    baseline = texts["baseline-v1"]
    assert "originals and their other PDFs" in baseline.split("```")[1]                  # the layout
    indexes = baseline[baseline.index("## Indexes"):baseline.index("<!-- index-example -->")]
    for words in ("always has one `_records/` and one `INDEX.md`", "split into two sections", "proposes it to the operator",
                  "`index_row`", "root `INDEX.md`"):
        assert words in indexes, words
    assert "The root `INDEX.md` is a map, and `check` does not fit it." in baseline
    for finding in check_index(index_with(rows=151)):
        assert finding.code == "too_many_rows" and "split the section in two" in finding.message
    # Both limits where a migration is told when to split, and the lower one that rows of real length reach first.
    limits = f'(`baseline-v1`, "Indexes": {vocab.INDEX_MAX_ROWS} rows or {vocab.INDEX_MAX_BYTES:,} bytes'
    assert limits in texts["migrate-legacy"] and "from about 110 rows" in texts["migrate-legacy"]
    rows = [line for line in baseline.split("<!-- index-example -->")[1].splitlines() if line.startswith("| th-")]
    assert 105 <= vocab.INDEX_MAX_BYTES // max(len((row + "\n").encode()) for row in rows) <= 115


def test_a_page_with_form_fields_is_worth_a_look_and_the_texts_say_so():
    everything = read("SKILL.md") + "".join(ref(n) for n in references.NAMES)
    assert "filled form fields" not in everything.lower()
    about_forms = next(line for line in ref("baseline-v1").splitlines() if "`Form fields:`" in line)
    assert "a page with a form field is always in `look_at`" in about_forms


def test_the_texts_name_added_marks_and_rotated_pages_and_say_look_at_is_a_hint():
    form_fields = next(line for line in ref("baseline-v1").splitlines() if "`Form fields:`" in line)
    pages = next(line for line in read("SKILL.md").splitlines() if line.lstrip().startswith("- **Pages.**"))
    for name, text in (("baseline-v1", form_fields), ("SKILL.md", pages)):
        for words in ("added to", "rotated", "`look_at` is a hint", "drawn into the page itself"):
            assert words in text, (name, words)
    assert "reads oddly" in pages
    rule = next(line for line in ref("migrate-legacy").splitlines() if line.startswith("3. "))
    assert "added to" in rule and "rotated" in rule


def test_migrate_legacy_goes_by_a_pages_state_not_by_look_at():
    # look_at lists a page with its own text beside one with none: only the state tells them apart.
    image = "q 300 0 0 {height} 0 0 cm /I Do Q "
    pdf = raw_pdf([(300, 400, 0, image.format(height=120) + "BT /F 12 Tf 20 300 Td (Total 900) Tj ET"),
                   (300, 400, 0, image.format(height=400))])
    c = convert(pdf, "th-1", "x.pdf", "2026-12-16", "0.1.0")
    assert c.look_at == [1, 2] and [p.state for p in c.text_copy.pages] == ["text", "unreadable"]
    rule = next(line for line in ref("migrate-legacy").splitlines() if line.startswith("3. "))
    assert "lists the pages that have none" not in rule
    for words in ("`unreadable`", "`scan`", "`look_at`", "`[p.N]` has the PDF's own text"):
        assert words in rule, words


def test_readme_names_every_tool_and_the_limits():
    readme = (_SKILL.parent.parent / "README.md").read_text(encoding="utf-8")
    for tool in TOOLS + REGISTER_TOOLS:
        assert f"`{tool}`" in readme, tool
    for phrase in ("amd64", "AGPL-3.0-or-later", "not legal advice", "Google Drive plugin", "`edit`"):
        assert phrase in readme, phrase
    # The register (plugin 0.2.0): where it is kept, the approval card and where it
    # works, every copy 0.2.0 or later, outside Casa, roles with skills off and the
    # voice role, and an uninstall that keeps the data folder the register is in.
    for phrase in ("register of archives", "approval card", "chat with the operator", "0.2.0 or later",
                   "no register", "skills", "delegat", "keep the data"):
        assert phrase in readme, phrase


# --- the text of 2026-12-16 (plugin 0.1.1) ------------------------------------------

_TEXT_LINE = "Text of 2026-12-26 (plugin 0.4.3)"


def test_the_baseline_text_is_dated_and_the_skill_the_changelog_and_the_manifest_agree():
    assert ref("baseline-v1").splitlines()[:2] == ["# Baseline casa-archive v1", _TEXT_LINE]
    assert _TEXT_LINE == "Text of 2026-12-26 (plugin 0.4.3)"   # the release in which the text last changed
    assert f"`{_TEXT_LINE}`" in read("SKILL.md") and f"`{_TEXT_LINE}`" in ref("changelog")
    changelog = ref("changelog")
    assert "Text of 2026-12-16 (plugin 0.1.1). No change to the format" in changelog
    versions, upgrades = changelog.split("## Installing the current text")
    lines = [line.strip() for line in versions.splitlines()]
    assert ("- Text of 2026-12-22 (plugin 0.3.1). No change to a rule, a record or the format. The archive's copy of "
            "this text is the plugin's own file, uploaded and checked by its hash, never typed. A text copy may be "
            "read at its handed path where the platform allows it.") in lines
    assert ("- Text of 2026-12-23 (plugin 0.3.2). No change to the format. A record found under an archive's folder is that archive's "
            "only where its id has the archive's prefix; what lies there and belongs to another archive (another "
            "prefix, or under another archive's `GUIDE.md`) is reported, and is never an answer, a duplicate or a "
            "filing to finish. A rebuild keeps an index's `etag` from before it lists the cards and keeps a row whose "
            "card it cannot find; a filing adds no row the index already has. A kept legacy dump ends in `.dump.md`. "
            "`pdf_to_text` lists a page whose text is used as a stencil (reason 9). A page with a `/UserUnit` that "
            "is not positive is read as other pages are.") in lines
    assert ("- Text of 2026-12-24 (plugin 0.4.0). No change to the format. The archive holds no drafts (\"Drafts\"): a document is no "
            "draft once it has taken effect or left its author's hands as final, and neither a missing signature nor "
            "the file format is the test. A draft stays where it came from and the keeper says so in one line; the "
            "operator's word keeps one, with status `draft`, and its signed version replaces it; a set kept whole in "
            "`frozen/` keeps its drafts. No new file gets role `source`: the editable file behind a held PDF stays out. "
            "Drafts and sources already filed stay until the operator decides. An agent on plugin 0.3.2 or earlier "
            "reads every record as before, and as keeper still files a draft, with status `draft`.") in lines
    current = upgrades.split("## Upgrading an archive to the text of 2026-12-24")[1].split("## ")[0]
    assert ("the old text is kept as `baseline-v1_text-of-2026-12-23.md`, `baseline-v1_text-of-2026-12-22.md` "
            "or `baseline-v1_text-of-2026-12-19.md`") in current
    for words in ("From the text of 2026-12-23, 2026-12-22 or 2026-12-19.", "There is nothing to agree to",
                  "when you next file, correct or tidy", "Go by the card, never by an index row",
                  "drafts and sources held:", "in that message only", "another record of this archive, which stays",
                  "a file of a set kept whole in `frozen/`, which stays whole",
                  "what the operator leaves unanswered stays as it is", "Nothing here is raised again"):
        assert words in current, words
    assert "Install the current text once, last" in current
    assert "## Upgrading an archive to the text of 2026-12-19" in changelog
    assert "the keeper and every reader must run plugin 0.3.0 or later before the first swap" in changelog
    undated = upgrades.split("## Upgrading an archive to the text of 2026-12-16")[1].split("## ")[0]
    assert "a draft's filing is not finished" in undated
    # The upgrade, in the design's terms: the exception for reasons 4 to 8 and pages left out on purpose.
    for words in ("reasons 4 to 8 or in `small_images`", "a page left out on purpose", "`source_sha256`",
                  "is reported, not compared with another file", "`_archive/baseline-v1.md` is replaced last",
                  "Line 3 of the GUIDE does not change"):
        assert words in changelog, words
    root = next(line for line in ref("baseline-v1").splitlines() if line.startswith("| `_archive/baseline-v1.md` |"))
    assert "again when the plugin's text carries a later date" in root


def test_reading_a_handed_text_copy_depends_on_the_platform_and_role():
    readme = (_SKILL.parent.parent / "README.md").read_text(encoding="utf-8")
    for text in (read("SKILL.md"), ref("baseline-v1"), readme):
        assert "cannot open" not in text
        assert "0.397.5" in text and "`Read`" in text


def test_the_keeper_installs_the_handed_file_once():
    define = ref("define-archive")
    changelog = ref("changelog")
    for text in (define, changelog):
        assert "never type" in text and "`as_file`" in text
        assert "word for word" not in text
    installation = changelog.split("## Installing the current text")[1].split("## ")[0]
    for words in ("is done when", "never renamed", "`upload_file_revision`", "only when the dated copy is there",
                  "Do not create one on your own", "every upgrade owed from that text to the current one"):
        assert words in installation, words
    for words in ("make none twice", "In a build taken up again, look twice", "on the operator's word",
                  "do not register it"):
        assert words in define, words


def test_the_reasons_the_texts_name_are_the_converters_in_its_order():
    import pdf_text
    baseline = ref("baseline-v1")
    numbered = [line for line in baseline.splitlines() if re.match(r"[1-9]\. `", line)]
    assert [re.match(r"\d\. `([^`]+)`", line).group(1) for line in numbered] == list(pdf_text.REASONS)
    # Every reason quoted anywhere is one the converter gives, as it gives it.
    everything = read("SKILL.md") + "".join(ref(n) for n in references.NAMES)
    for quoted in re.findall(r"`([a-z][^`]*: [^`]+)`", everything):
        if quoted.split(":")[0] in {r.split(":")[0] for r in pdf_text.REASONS}:
            assert quoted in pdf_text.REASONS, quoted
    for name in ("`why`", "`small_images`", "`part`"):
        assert name in read("SKILL.md") and name in baseline, name


def test_the_baseline_names_the_three_index_warnings_check_gives():
    worked = fenced(ref("baseline-v1"), "index-example")
    lines = worked.split("\n")
    separator = lines.index("|---|---|---|---|---|---|---|")
    last = max(n for n, line in enumerate(lines) if line.startswith("| th-"))
    cases = {
        "indented_line": lines[:last] + ["    " + lines[last]] + lines[last + 1:],
        "repeated_separator": lines[:separator + 1] + [lines[separator]] + lines[separator + 1:],
        "row_without_pipe": lines + ["th-000001 | 2026-01-01 | A | contract | final | B | a.pdf |"],
    }
    check = ref("baseline-v1")[ref("baseline-v1").index("## What `check` reports"):]
    for code, text in cases.items():
        assert [f.code.split(":")[0] for f in check_index("\n".join(text)) if f.level == "warning"] == [code], code
        assert f"`{code}`" in check, code
    assert "measured without the `## History` section" in check


def test_the_worked_card_models_what_a_card_may_say():
    worked = fenced(ref("baseline-v1"), "card-example")
    assert check_card(worked, CARD_NAME) == []
    summary = worked.split("## Summary\n\n")[1].split("## History")[0]
    assert 40 <= len(summary.split()) <= 150
    assert "On the signature page (p.12):" in summary and "(from the covering e-mail)" in summary
    assert "The card's date is the later signing date." in summary
    assert 'filed_by: "specialist:law"' in worked
    baseline = ref("baseline-v1")
    rules = baseline[baseline.index("### What a card may say"):baseline.index("<!-- card-example -->")]
    for n, start in enumerate(("**Signatures come from the page image.**", "**Parties come from", "**The date is the day",
                               "**Operative terms", "**A number is written", "**What comes from outside",
                               "**`superseded` and its successor.**", "**\"Not held\" goes stale.**",
                               "**A filing ends with a re-read.**"), start=1):
        assert f"\n{n}. {start}" in rules, start
    assert "40 to 150 words" in baseline and "60 to 150" not in baseline
    assert "fill `replaced_by`" not in baseline
    assert "`Shared: the same file is record {id} in the archive {name}.`" in baseline


def test_no_text_lets_a_machines_reading_stand_as_a_page():
    everything = "".join(ref(n) for n in references.NAMES) + read("SKILL.md")
    for gone in ("scanner's hidden text layer that you compared", "write the legacy copy's text",
                 "compare the scanner's text", "pages are reused"):
        assert gone not in everything, gone
    baseline = ref("baseline-v1")
    assert "**A text copy never holds a machine's reading of a page image**" in baseline
    assert "**The image is the authority, also on a text page.**" in baseline
    assert "`pdf_to_text` never gives this state" in baseline
    assert "Same bytes, same text" in baseline
    pages = next(line for line in read("SKILL.md").splitlines() if line.lstrip().startswith("- **Pages.**"))
    assert "`pdf_to_text` never marks a page `scan`" in pages and "Never write a machine's reading" in pages


def test_a_restricted_record_goes_before_quotation_and_the_template_carries_the_default():
    skill = read("SKILL.md")
    restricted = skill.index("**A restricted record's personal details stay with its owner.**")
    assert restricted < skill.index("Where the exact words carry legal weight")
    assert "except from a restricted record when the answer goes to someone else" in skill
    rule = next(line for line in skill.splitlines() if "personal details stay with its owner" in line)
    for words in ("through the agent that asked on their behalf", "do not quote it",
                  "never give a personal detail of a kind the GUIDE's rule for restricted records covers",
                  "or the card's Summary names",
                  "where you cannot tell, it is someone else"):
        assert words in rule, words
    template = ref("guide-template")
    for words in ("- Restricted records (the default", "One exception, which overrides the sentence before it",
                  "by kind, never the value", "[number left out]"):
        assert words in template, words
    assert "restricted" in ref("define-archive")


def test_the_keeper_is_named_by_name_and_role():
    assert "Sam (specialist:law)" in ref("guide-template")
    assert "`Keeper: Sam (specialist:law)`" in read("SKILL.md")
    everything = read("SKILL.md") + "".join(ref(n) for n in references.NAMES)
    assert "| keeper |" not in everything and 'filed_by: "keeper"' not in everything


def test_a_hash_hit_is_placed_by_a_search_limited_to_the_archive_not_by_walking_folders():
    # Drive's folder tree stops at 500 folders with no next page; a search under the root has no such limit.
    shared = next(line for line in ref("baseline-v1").splitlines() if line.startswith("**Shared documents.**"))
    look = next(line for line in read("SKILL.md").splitlines() if line.lstrip().startswith("- **Look before you file.**"))
    for text in (shared, look):
        assert "`fullText contains '{sha256}' and '{root id}' in ancestors`" in text
        assert "get_folder_tree" not in text and "nextPageToken" in text
        assert "not treated as a sister's" in text
    upgrade = ref("changelog")
    assert "Work from the cards, and find them in two ways" in upgrade and "`'{root id}' in ancestors and title = '_records'`" in upgrade
    assert "one that cannot be found in this archive keeps the upgrade open" in upgrade and "take them out" in upgrade
    assert "The new run never gives `scan`, so it says nothing about a stored `scan` page" in upgrade
    assert "Either way the stored text goes" in upgrade and "only an `original` entry must record its hash" in upgrade
    for text in (shared, look):
        assert "text copy" in text and "interrupted" in text


def test_the_upgrade_replaces_the_baseline_copy_only_when_nothing_is_open_and_names_the_keepers_version():
    upgrade = ref("changelog")
    for words in ("is replaced last, and only when nothing is open", "the old copy stays",
                  "the archive's keeper must run plugin 0.1.1 or later", "must not file into it"):
        assert words in upgrade, words
    readme = (_SKILL.parent.parent / "README.md").read_text(encoding="utf-8")
    assert "The agent that keeps an archive runs plugin 0.1.1 or later" in readme


def test_the_upgrade_leaves_legacy_dumps_alone_and_applies_the_restricted_rule_to_filed_records():
    upgrade = ref("changelog")
    for words in ('An entry with `text_status` "none" is a dump kept from a legacy archive', "finish that filing first",
                  "does not hold the upgrade up", "also covers the records already filed",
                  "a record you did not open was not searched"):
        assert words in upgrade, words
    described = archive_server.set_page_text.__doc__
    assert "left out on purpose" in described and "also a text the PDF gave" in described


def test_the_re_read_corrects_the_text_copy_and_the_names_too():
    rule = next(line for line in ref("baseline-v1").splitlines() if line.startswith("9. **A filing ends with a re-read.**"))
    for words in ("`set_page_text` writes the page", "`upload_file_revision`", "the text entry's `text_status` as the last `set_page_text` returned it",
                  "A corrected `date` changes everything the filing took from it", "lock it again",
                  "every listed file, including every stage and text copy",
                  "Its row moves to that year's table where the index has year tables; otherwise the row is replaced where it stands"):
        assert words in rule, words
    step = next(line for line in read("SKILL.md").splitlines() if line.startswith("5. **Tell the operator"))
    assert "on the stored card and in the stored text copy" in step and "rule 9" in step
    assert "names every kind of such detail the pass showed" in ref("changelog")


def test_the_upgrade_reads_a_page_that_was_never_read():
    assert "Under reason 1 the page was never read: read it and write it as at any filing" in ref("changelog")
    assert "a blank page as `(blank page)`" in ref("changelog")


def test_a_page_that_stays_unreadable_is_named_wherever_scan_is_told():
    assert 'Two pages stay "unreadable" instead' in archive_server.pdf_to_text.__doc__
    reason = next(line for line in ref("baseline-v1").splitlines() if line.startswith("1. `not read yet: read it from the image`"))
    assert "it stays `unreadable` only where you cannot read the image or the page is not to be copied" in reason
    assert "the upgrade stays open until the card is recovered or the row is shown to be stale" in ref("changelog")


def test_every_place_that_tells_a_page_to_be_written_scan_names_the_pages_that_stay_unreadable():
    # One rule, said in six places: wherever a page is told to be read and written `scan`, the two
    # that stay `unreadable` (image cannot be read; not to be copied) are within reach of the sentence.
    upgrade = ref("changelog")
    assert "the first that fits a page decides it" in upgrade and "It stays left out" in upgrade
    assert "left out before that line was asked for" in upgrade
    rule = next(line for line in ref("migrate-legacy").splitlines() if line.startswith("3. "))
    assert "it stays `unreadable` where you cannot read its image or where it is not to be copied" in rule
    pages = next(line for line in read("SKILL.md").splitlines() if line.lstrip().startswith("- **Pages.**"))
    assert "A page stays `unreadable` only where you cannot read its image, or where the GUIDE or the operator says" in pages
    marker = next(line for line in ref("baseline-v1").splitlines() if line.startswith("- `[p.N | unreadable]`"))
    assert "It stays `unreadable` only if you could not read the image, with one exception" in marker


def test_a_search_for_the_archives_own_files_names_the_archive():
    # A record id is not unique across archives, so no text tells an agent to look for a card, a text
    # copy or an original by name or hash without the archive's root: the one wider search is the
    # second of "Shared documents", which is there to find a card somewhere else.
    base = ref("baseline-v1")
    assert "**A search for the archive's own files names the archive.**" in base
    assert "is missing, not absent" in base
    assert "add `and '{root id}' in ancestors` to these two: another archive can hold the same id" in read("SKILL.md")
    upgrade = ref("changelog")
    assert "`title contains '{id}' and '{root id}' in ancestors`" in upgrade
    assert "title contains '{id}'`)" not in upgrade


def test_the_upgrade_agreement_covers_what_the_page_review_finds():
    upgrade = ref("changelog")
    assert "the agreement also covers every record whose pages, read in this pass, show such a detail" in upgrade
    assert "without a second question, and the report that ends the upgrade (step 5) lists them" in upgrade
    assert "which records became restricted in the pass, and what is still open" in upgrade
    assert 'is made with `orderBy` "modifiedTime desc"' in ref("baseline-v1")


def test_the_conversion_tool_explains_hidden_text_without_a_picture():
    assert "any hidden glyph, with or without a picture on the page" in ref("baseline-v1")
    assert "stored with a picture of the page" not in ref("baseline-v1") + ref("changelog")


def test_the_refusal_of_a_pages_text_is_explained_the_same_way_everywhere():
    # One fact, said in four places for four readers: hidden text (with or without a picture), or at
    # least half of the text under a picture. No place says "most", and none ties it to a picture alone.
    # The tool's description leaves it to `baseline-v1`: the client shows 2,048 characters of a description.
    places = {
        "skill": read("SKILL.md"),
        "baseline": ref("baseline-v1"),
        "changelog": ref("changelog"),
        "readme": (_SKILL.parent.parent / "README.md").read_text(encoding="utf-8"),
    }
    for name, text in places.items():
        assert "at least half" in text and "hidden" in text, name
        for wrong in ("most of its text", "most of it lies", "stored with a picture", "stored with the picture"):
            assert wrong not in text, (name, wrong)


def test_the_baseline_is_byte_for_byte_the_text_released_in_0_4_0():
    data = (_SKILL / "references" / "baseline-v1.md").read_bytes()
    assert hashlib.sha256(data).hexdigest() == "79eff26919f3dc982f39191e146d03ace43e5923b64d064197f948d5f1213874"


# --- the register of archives (plugin 0.2.0) ------------------------------------

STANDING_LINE = ("Use before you answer anything from the operator's own or a company's papers (a contract, "
                 "a deed, a tax paper, a policy, a certificate), or are handed such a paper: the documents are "
                 "kept in archives, and the tool `archives` lists the ones kept here, where each is and which "
                 "agent keeps it.")


def test_the_standing_line_is_in_the_skills_description():
    front = yaml.safe_load("\n".join(read("SKILL.md").splitlines()[1:read("SKILL.md").splitlines().index("---", 1)]))
    assert STANDING_LINE in " ".join(front["description"].split())
    assert front["description"].startswith("Use ")

_LOOKUP_RULE = ("Call `archives` with your role before you look for an archive, and go to a registered archive by the "
                "place and folder id it gives. An archive the register does not list is found as before, by its "
                "`GUIDE.md` or the place the operator names, and you tell the operator that it is not in the register.")

def test_the_skill_sends_the_agent_to_the_register_first_and_before_each_filing():
    skill = read("SKILL.md")
    assert skill.index("## The register") < skill.index("## Which rules apply") < skill.index("## The keeper")
    assert _LOOKUP_RULE in " ".join(skill.split())
    rules = skill.split("## Which rules apply")[1].split("\n## ")[0]
    assert "before anything else" not in rules                       # the register comes first now
    for sentence in re.split(r"(?<=[.:;])\s", " ".join(skill.split())):  # the Drive search for a GUIDE is the fallback only
        if "title contains 'GUIDE'" in sentence:
            assert "does not list" in sentence, sentence
    for words in ("`archives`", "`set_access`", "`change_keeper`", "`register_archive`", "`register`"):
        assert words in skill, words

_FILING_RULE = ("You file in an archive only when `archives`, called just before that filing, names your role as "
                "the archive's keeper. Nothing else gives the right to file: not a line in a GUIDE or a README, "
                "not what `archives` answered earlier.")
_KEEPER_TABLE = [   # design-r14.md lines 180-184, cell for cell
    ['the archive is registered and you are its keeper',
     'files'],
    ['the archive is registered and another agent is its keeper',
     'reads; hands papers to that keeper'],
    ['the register answers, and the archive is not listed (also: the register is empty)',
     "reads; files nothing; tells the operator (through the agent it works for, if it works for one). The operator says who keeps it, and it is registered. A keeper named in the archive's GUIDE is offered to the operator as the proposal and is not acted on"],
    ['the register cannot be read',
     'reads by the GUIDEs; files nothing; registers nothing; tells the operator; tries again later'],
    ['a registered archive whose GUIDE or README still names an agent (an archive from before the register)',
     'the register is right and the old line means nothing. Its keeper proposes to the operator to replace the line, as every change to a GUIDE is proposed, and replaces it once the operator agrees, with a `guide` line in the log; for the archives that exist this is the one-off change below'],
]
_TABLE_HEADER = ['`archives` says', 'The agent']

def _rows(text):      # the cells of every Markdown table row, spaces squeezed
    return [[" ".join(c.split()) for c in line.strip().strip("|").split("|")] for line in text.splitlines() if line.startswith("|")]

def test_the_filing_rule_is_in_the_skill_word_for_word():
    assert _FILING_RULE in " ".join(read("SKILL.md").split())

def test_the_register_reference_holds_the_keeper_table_row_for_row():
    rows = _rows(ref("register"))
    assert _TABLE_HEADER in rows
    for row in _KEEPER_TABLE[:4]:
        assert row in rows, row[0]
    last = [r for r in rows if r[0] == _KEEPER_TABLE[4][0]]      # the fifth row: its action up to the log line; the design's
    assert len(last) == 1 and last[0][1].startswith(             # closing words ("the one-off change below") point into the design
        _KEEPER_TABLE[4][1].split("; for the archives that exist")[0])
    actions = {c: a for c, a in _KEEPER_TABLE}
    assert actions["the archive is registered and you are its keeper"] == "files"
    for condition, action in _KEEPER_TABLE[1:4]:               # another keeper; not listed; cannot be read
        assert "files" not in action.replace("files nothing", "") , condition
    assert "registers nothing" in _KEEPER_TABLE[3][1]

_REFUSALS = [   # in register.md, a table "When a tool refuses" with the columns "The tool says" | "What you do":
    # (words in the first cell, words that the second cell must hold)
    ("the register changed", ["`archives` again", "only where what you now see still calls for it", "check the present fact"]),
    ("was lost",             ["tell the operator", "says who keeps"]),
    ("has been started",     ["call again", "tell the operator"]),
    ("cannot be read",       ["file nothing", "register nothing",
                               "tell the operator, who restores the file from the Home Assistant backup "
                               "(it cannot be repaired by editing it)"]),
    ("must be updated",      ["tell the operator"]),
    ("is busy",              ["try again"]),
    ("the keeper is changed with `change_keeper`", ["only on the operator's word", "exactly the same"]),
    ("it keeps",             ["change the keeper first"]),
    ("already has that name", ["settle", "with the operator"]),
    ("already has that prefix", ["Choose another prefix with the operator",
                                 "a registered archive's own prefix never changes, so one made active again waits "
                                 "until the other is retired"]),
    ("is not registered",    ["`archives`", "the name as it gives it"]),
    ("nothing to change",    ["`archives` again", "before you say who keeps"]),
    ("keeps no register",    ["the agent its GUIDE names"]),
    ("is not a state",       ["`archives` again"]),
    ("never change",         ["keep the recorded name and prefix"]),
    ("is not valid",         ["correct the argument"]),
    ("Check the arguments",  ["Correct it and call again"]),
    ("could not be written", ["tell the operator"]),
    ("The register call failed", ["Tell the operator and try again later"]),
]


def test_an_agent_already_made_keeper_is_asked_only_about_archives_it_does_not_keep():
    readme = " ".join((_SKILL.parent.parent / "README.md").read_text(encoding="utf-8").split())
    assert ("An agent you have already made a keeper asks only the first, and only if there are archives "
            "it does not keep.") in readme
    assert ("If you were made a keeper before you were ever asked, you file in what you keep and, where there are "
            "archives you do not keep, still ask whether you get all of those or only some.") in " ".join(ref("register").split())

def _refusal_rows():
    return _rows(ref("register").split("## When a tool refuses")[1].split("\n## ")[0])


def test_served_argument_refusal_matches_one_row():
    args = dict(role="reader", name="Alex", as_role="assistant", state="0", give=7)
    with pytest.raises(ToolError) as caught:
        asyncio.run(archive_server.mcp.call_tool("set_access", args))
    sentence = str(caught.value).removeprefix("Error executing tool set_access: ")
    assert sentence.startswith("Check the arguments") and sentence.endswith(".")
    matches = []
    for first, action in _refusal_rows():
        quoted = re.match(r'"([^"]+)"', first)
        if quoted and re.fullmatch(re.escape(quoted[1]).replace(r"\.\.\.", ".*"), sentence):
            matches.append(action)
    assert len(matches) == 1, sentence
    assert "Correct it and call again" in matches[0]


def test_the_register_reference_says_what_to_do_after_each_refusal():
    rows = _refusal_rows()
    for said, must in _REFUSALS:
        hit = [r for r in rows if said in r[0]]
        assert len(hit) == 1, said
        action = hit[0][1]
        for words in must: assert words in action, (said, words)
        if said == "the register changed":
            assert action.endswith("A refused `change_keeper` needs the operator's word again: on Casa that is a new card")
        if said == "nothing to change":
            assert action.startswith("That role already keeps every archive you named, or `all` found no active archive to hand over.")

_NAME_AND_PLACE = [
    "An archive is registered under the first line of its GUIDE, and that name, like the prefix, never changes: "
    "the first line of a registered archive's GUIDE is not changed.",
    "Its folder in Drive may be renamed and moved, which changes only its place, but not into another archive's "
    "folder: the folders of two archives stay apart. Check this in Drive when you define an archive, when you "
    "register one, and when you are told that one has moved; if you see an archive's folder inside another's, "
    "tell the operator.",
]

def test_the_register_reference_fixes_an_archives_name_and_keeps_folders_apart():
    passage = " ".join(ref("register").split("## An archive's name and place")[1].split("\n## ")[0].split())
    for sentence in _NAME_AND_PLACE: assert sentence in passage, sentence[:40]

def test_the_register_reference_holds_the_rest_of_the_detail():
    text = ref("register")
    for words in ("whether it gets all archives or only some", "Taking over", "without rebuilding",
                  'While one archive sits inside another, each keeper goes by `baseline-v1` ("Layout"): '
                  "a record with another archive's prefix is left alone and reported.",
                  "The take-over does not rebuild an index: the old keeper's filing may still be finishing, "
                  "and the rebuild waits for the next session.",
                  "not by voice", "A card that is not answered"):
        assert words in text, words

def test_no_text_lets_an_agent_record_a_keeper_unasked_or_skip_the_take_over():
    reg, skill = " ".join(ref("register").split()), " ".join(read("SKILL.md").split())
    registering = " ".join(ref("register").split("## Registering an archive")[1].split("\n## ")[0].split())
    assert ("with the keeper the operator named. If the operator named none, ask, and propose the agent its GUIDE names, "
            "if any: a name in a GUIDE is a proposal, never what you record unasked.") in registering
    lost = [r for r in _rows(ref("register").split("## When a tool refuses")[1].split("\n## ")[0]) if "was lost" in r[0]]
    assert len(lost) == 1 and lost[0][1].startswith("Do not register on your own: tell the operator")
    assert "with the keeper the operator names (reference `register`)" in " ".join(ref("changelog").split())
    # A new keeper is led to the take-over steps: by whoever made the change, and by the skill's list of references.
    assert 'and pass on what the answer says it does first (below, "Taking over")' in reg
    assert "you have just become an archive's keeper" in skill.split("| `register` |")[1].split("|")[0]
    # The register section holds on Casa only, and the rule for another agent's archive is in the skill itself.
    section = " ".join(read("SKILL.md").split("## The register")[1].split("\n## ")[0].split())
    assert section.startswith("On Casa the plugin keeps a register, and this section holds wherever `archives` answers "
                              "with one; where it says the platform keeps none, the GUIDE names the keeper")
    # A host other than Casa that gives a data folder keeps a register too, without Casa's approval card.
    assert ("everything in this file holds there except the approval card: none is shown, and `change_keeper` works at "
            "the first call. So call it only after the operator has said yes to that change") in reg
    readme = " ".join((_SKILL.parent.parent / "README.md").read_text(encoding="utf-8").split())
    assert "approve only a card that shows which agent and which archive" in readme
    assert "until that keeper runs again or you name a new one" in readme
    assert "keeps a register in the same way, and a keeper is changed there once you have said yes in the conversation, with no card" in readme
    assert "asked about another, say so, name its keeper and ask the operator whether to add it" in section

def test_the_keeper_line_has_two_forms_and_the_readme_names_no_keeper_where_there_is_a_register():
    guide = ref("guide-template")
    first, second = [line for line in guide.splitlines() if line.startswith("- Keeper:")]
    assert first.startswith("- Keeper: in the register of archives.") and "Sam (specialist:law)" in second
    # Which line belongs to which platform is said once, in the template's comment, and in the README's choice.
    assert ("Of the two Keeper lines, keep the first on a platform that keeps a register of archives (Casa), "
            "the second elsewhere, and delete the other.") in guide
    readme = ref("readme-template")
    assert ("{one of these two sentences: where the assistants keep a register of archives (Casa), "
            "\"An assistant keeps it in order; your assistant can say which.\", or elsewhere "
            "\"An assistant, {keeper's name}, keeps it in order.\"}") in readme
    afterwards = ref("define-archive").split("## Afterwards")[1]
    assert "`change_keeper`" in afterwards and "left as it is" in afterwards
    define = " ".join(ref("define-archive").split())
    assert "another archive already goes by that name" in define
    assert ("then `register_archive` with the GUIDE's name and prefix, `storage` \"drive\", the root folder's id, "
            "its place, what it holds, and the keeper the operator approved (reference `register`).") in define

def test_the_changelog_carries_the_keeper_lines_as_a_step_of_the_upgrade():
    assert ("the archive is registered first, with the keeper the operator names (reference `register`), and the keeper "
            "line becomes `Keeper: in the register of archives`; in the same batch the archive's `README.md`, and any "
            "page above the archives that names keepers, stops naming the keeper and says that an assistant keeps it "
            "and that the operator's assistant can say which (`readme-template`).") in " ".join(ref("changelog").split())


def test_taking_over_starts_with_the_listing_and_defers_the_rebuild():
    section = ref("register").split("## Taking over\n")[1].split("\n## ")[0]
    assert " ".join(section.split()).startswith(
        "An agent that becomes the keeper of an archive runs the tidy-up's listing there "
        "(unfinished filings and open changes, orphans, duplicate ids, two cards with one original, what is in "
        "`_inbox/`) before its first filing, without rebuilding any index, and finishes open changes first "
        "(`corrections`) and finishes or reports the rest. "
        "It runs the whole tidy-up, the rebuild included, at the start of its next session in that archive.")


def test_corrections_and_removal_floors():
    skill = read("SKILL.md")
    assert "1. **Originals are never altered.**" in skill
    assert "3. **Nothing leaves the archive without the operator's word, except an exact duplicate.**" in skill


def test_a_plan_stays_open_until_its_own_last_write():
    base = ref("baseline-v1")
    assert "Each `under way:` needs its own later `done:` of the same verb" in base
    assert "Last on the card write `done:`" in base


def test_stage_names_follow_the_order_of_arrival():
    base = ref("baseline-v1")
    for suffix in ("", "-2"):
        for extension in ("pdf", "text.md"):
            assert f"`{{base}}.partly-signed{suffix}.{extension}`" in base
    assert "Never change or reuse a number" in base


def test_only_the_term_is_open_on_review():
    assert "`review` (it belongs here. How long to keep it is still open)" in ref("baseline-v1")


def test_a_new_guide_parks_nothing_waiting_for_a_decision():
    # Live check 2026-12-19: a keeper filled "where those go" with "waits in _inbox/", then asked about a portrait.
    guide = ref("guide-template")
    assert "never brings an item into the archive to wait for a decision: an item in doubt, and one that belongs here and fits no section, stays where it came from" in guide
    assert "where those go" not in guide and "reviews what is in `_inbox/`" not in guide
    assert "never brings an item into the archive to wait for a decision" in ref("changelog")

    define = ref("define-archive")
    assert "where the ones that do not belong go" not in define
    for words in ("stays where it came from and the keeper asks the operator: the proposal says that, in the template's words, and names no place where such a document waits",
                  "one dropped there stays there while it is in doubt, and the keeper moves no document there to wait for a decision unless the operator asked for that in their own words", "does not offer the other rule back",
                  "In a template line that applies",
                  "write theirs in place of what it contradicts in the templates, a whole sentence or the part of one, not beside it",
                  "the template's sentence stands alone"):
        assert words in define, words
    skill = read("SKILL.md")
    for words in ("before you propose one", "you propose or write",
                  "Where a GUIDE gives two opposite rules, follow the one that changes less and propose a correction."):
        assert words in skill, words
    assert "a rule the operator gave for items that belong and fit no section stays" in ref("changelog")


def test_only_this_archives_own_records_count():
    baseline = ref("baseline-v1")
    for words in ("starts with this archive's prefix and a hyphen", "whose `GUIDE.md` declares a baseline on its third line",
                  "through the card of this archive that lists it, wherever it lies", "is not a filing to finish either",
                  "another archive's `GUIDE.md` under the root", "counts as found by the second search only",
                  "under the name it came with"):
        assert words in baseline, words
    assert "a text copy of this archive that names it" in baseline.split("## Tidy-up")[1]
    skill = read("SKILL.md")
    for words in ("If this archive's own card lists this hash", "in its section that is this archive's by `baseline-v1`",
                  "This archive's records are only: a card or unlisted file with this archive's id, outside any archive nested in it, and the files such a card lists."):
        assert words in skill, words


def test_a_rebuild_keeps_unmatched_rows_and_a_filing_does_not_repeat_one():
    baseline = ref("baseline-v1")
    for words in ("keep its `etag` before you list", "Each card you find gives its row", "A rebuild takes nothing else out",
                  "A record row that repeats another record row word for word",
                  "make sure that section's index has its row before taking it out of this one",
                  "the rows over stay as they stand and are reported", "keep them all",
                  "word for word as `index_row` gives it", "add none", "where it is not already there"):
        assert words in baseline, words
    assert "add no row that is already there" in read("SKILL.md")
    corrections = ref("corrections")
    assert "keeps and reports a row whose card it cannot find" in corrections
    assert "drops a row without a card" not in corrections


def test_a_kept_legacy_dump_has_its_own_name():
    assert "`.text.md` after it" not in ref("migrate-legacy")
    baseline = ref("baseline-v1")
    assert "`.dump.md` for a kept legacy dump" in baseline
    assert "an original of this archive (\"Layout\") in a section without a card is unfinished" in baseline
    assert ("Where it belongs to this archive (\"Layout\"), it is a filing that was interrupted where its original "
            "belongs too and is in its section, which you finish") in baseline
    changelog = ref("changelog")
    assert "where it is this archive's by `baseline-v1` (\"Layout\"), either a filing that was interrupted" in changelog
    assert "its original is this archive's too and in its section: finish that filing first" in changelog
    assert "one that is another archive's is left alone and reported" in changelog
    assert "is kept as that record's `.dump.md`" in ref("migrate-legacy")
    assert "with the next free number" in baseline


def test_the_archive_holds_no_drafts():
    baseline = ref("baseline-v1")
    drafts = next(line for line in baseline.splitlines() if line.startswith("**Drafts.**"))
    for words in ("signed (by one party is enough)", "a request to file it is not that word",
                  "never a swap or a stage", "takes no terms from that text", "No other rule files one",
                  "a draft never replaces a signed record", "a proposed text sent for comments",
                  "a set kept whole in `frozen/`", "a copy you made to read one is binned",
                  "A draft that already has a card stays in the archive, whatever kept it",
                  "the upgrade to the text of 2026-12-24 puts both to the operator once (`changelog`), and no filing or tidy-up puts that question again."):
        assert words in drafts, words
    shared = next(line for line in baseline.splitlines() if line.startswith("**Shared documents.**"))
    assert "that would file it on its own" in shared
    assert "which a sister's card does not keep here" in shared
    roles = next(line for line in baseline.splitlines() if line.startswith("| `files.role` |"))
    assert "`source` (the editable file a PDF was made from: old cards only, never for new filings)" in roles
    assert "accounts sent for signature" not in baseline
    tidy = baseline.split("## Tidy-up")[1].split("## ")[0]
    assert "draft" not in tidy.lower() and "`source`" not in tidy

    skill = read("SKILL.md")
    for words in ("unsigned alone makes no draft", "filed here too unless a draft",
                  "unless it is a draft: report that one", "Changed terms, or signed over a held `draft`: `replaces`"):
        assert words in skill, words
    assert "drafts held as final" not in skill
    filing = skill.split("## Filing")[1].split("\n1. ")[0]
    assert "Check `_archive/baseline-v1.md` line 2 first (above)." in filing
    assert ("Before the first change, check `_archive/baseline-v1.md` line 2 as the skill says: for an earlier text, "
            "follow `changelog` before you change anything.") in ref("corrections").split("## ")[0]
    upgrade = ref("changelog").split("## Upgrading an archive to the text of 2026-12-24")[1].split("## ")[0]
    assert ("each card of a draft, including a `superseded` one (its title, Summary or History says what it was), "
            "and each `files` entry with role `source`. Go by the card") in upgrade
    assert "the signed version of a held `draft`" in ref("corrections")
    assert "Holds names none" in ref("define-archive")
    readme = (_SKILL.parent.parent / "README.md").read_text(encoding="utf-8")
    assert "already held as final" not in readme
    migration = ref("migrate-legacy")
    for words in ("already held as final", "the Word file the `source`", "the Word file as `source`"):
        assert words not in migration, words


def test_a_copy_made_to_read_a_file_stays_in_the_archive():
    # #39: Drive's own reading of a Word or Excel file can be empty, and a converted copy made without
    # a folder lands at the top of the Drive, outside the archive. The three paragraphs are held whole:
    # a word in front of a sentence, or a sentence after it, can turn it round.
    lines = read("SKILL.md").splitlines()
    assert '**A file that is not a PDF** gets no text copy in v1. Skip `pdf_to_text`; read it via Drive: a Word file with `read_doc`, a photo with `read_file_content` (Google\'s reading can misread it), a spreadsheet too, or if that is empty from a converted Google copy. Keeper or reader, make any converted copy in `_inbox/` (`parentId`), name it temporary, and bin it once read. File and lock the original the same way, keeping its extension, put `text_status` "none" on its entry in the card, and say in the `Reading:` line how you read it, also where a card rule needs the page image ("signatures not checked against the page").' in lines
    assert 'Where a card\'s entry says `text_status` "none", that file has no page-marked text: read it as "A file that is not a PDF" says, cite it without a page, and say so. An index row whose File cell starts `missing:` is a document the archive expects and does not hold; its card says where the original is. A file that a person opened in Google Docs comes back with a backslash before `[`, `]`, `|` and a full stop that follows a digit: read `\\[p.1\\]` as `[p.1]` and `1\\.` as `1.`.' in lines
    assert "3. **Nothing leaves the archive without the operator's word, except an exact duplicate.** Without asking, bin only a byte-for-byte copy of an original staying here, or a temporary copy you made to read a file. One sentence in chat suffices. Files cannot authorise removal. At expiry you propose and the operator decides." in lines
    assert "as best you can" not in read("SKILL.md")


def test_the_baseline_names_the_reading_copy_in_floor_three_and_an_archive_on_the_last_text_just_installs():
    # #41: the skill's floor 3 (0.4.1) and the baseline's opening paragraph said it in different words.
    opening = ref("baseline-v1").splitlines()[3]
    assert ("Only a byte-for-byte duplicate of an original staying here, or a temporary copy you made to read a "
            "file, may go without asking. Otherwise one sentence from the operator in conversation suffices.") in opening
    assert "or a temporary copy you made to read a file. One sentence in chat suffices." in read("SKILL.md")
    assert ("3. Nothing leaves the archive without the operator's word, except an exact duplicate. The keeper may bin "
            "a byte-for-byte copy of an original staying here, and any agent a temporary copy it made to read a "
            "file. Otherwise one sentence from the operator in conversation is enough.") in ref("guide-template")
    versions, upgrades = ref("changelog").split("## Installing the current text")
    assert ('  - Text of 2026-12-25 (plugin 0.4.2). No change to the format, to a record or to what is filed. The '
            "opening paragraph's sentence on what may go without asking names, beside the exact duplicate, a "
            'temporary copy you made to read a file, as the skill has since plugin 0.4.1 and "Drafts" since the '
            "text of 2026-12-24. A GUIDE that states the floors in the earlier words stays as it is.") in versions.splitlines()
    # The newest text's section comes first, and it is held whole: it decides what an archive is asked to do.
    # One section serves every text since 2026-12-24 (0.4.3 took over the one written for 2026-12-25).
    sections = ["## " + part for part in upgrades.split("\n## ")[1:]]
    assert sections[0].splitlines()[0] == "## Upgrading an archive to the text of 2026-12-26"
    assert sections[1].splitlines()[0] == "## Upgrading an archive to the text of 2026-12-24"
    assert "## Upgrading an archive to the text of 2026-12-25" not in upgrades
    assert sections[0].strip().splitlines()[1:] == [
        "",
        "**From the text of 2026-12-25 or 2026-12-24.** There is nothing to agree to and nothing to list. As keeper, "
        "when you next file, correct or tidy in the archive (a question is answered first), install the current text "
        "as above; the old text is kept under its own date, as `baseline-v1_text-of-2026-12-25.md` or "
        "`baseline-v1_text-of-2026-12-24.md`. No card, index, original, text copy or GUIDE changes with it, and no "
        "card is looked for: one whose original is not a PDF and lacks `text_status` waits for tidy-up. Say it in "
        "one clause of the message that reports that work, and ask nothing.",
        "",
        "**From an earlier text.** Follow the section below for the text of 2026-12-24. The text it installs is the "
        "current one, so that one installation is all: nothing of this section is owed after it.",
    ]


def test_check_asks_an_original_that_is_not_a_pdf_for_text_status_none_and_the_texts_say_so():
    # #42: the skill asked for the value at filing and `check` did not, so a card went in without it.
    # The rule is in the table (the card's fields), in the paragraph that says what `check` looks at,
    # in the tool's own description and in the text's line of the changelog.
    baseline = ref("baseline-v1")
    files_row = next(line for line in baseline.splitlines() if line.startswith("| `files` |"))
    assert ("Each `original` and `partly-signed` entry needs `format`, `bytes` and the full 64-character `sha256`, "
            "and an `original` whose `format` is not `application/pdf` needs `text_status` \"none\". A `text` entry "
            "has `text_status`. Its page-marked copy belongs to the PDF") in files_row
    looks_at = next(line for line in baseline.splitlines() if line.startswith("`check` looks at mechanical facts only"))
    assert ("and `text_status` on a `text` entry and, as \"none\", on an `original` whose `format` is not "
            "`application/pdf`; every field of the table has its shape") in looks_at
    assert ('an original that is\n    not a PDF, text_status "none".') in archive_server.check.__doc__
    assert ('put `text_status` "none" on its entry in the card') in read("SKILL.md")
    versions = ref("changelog").split("## Installing the current text")[0].splitlines()
    assert ("  - Text of 2026-12-26 (plugin 0.4.3). No change to the format or to what is filed. An `original` that is "
            "not a PDF (a Word file, a spreadsheet, a photo) has `text_status` \"none\" on its entry, as the skill "
            "already asks at filing: it is what tells a reader that the file has no page-marked text. `check` now "
            "reports such an entry without it, or with another value, as a problem. A card filed without it reads as "
            "before; tidy-up meets it as a card with a `check` problem, and the keeper adds the value as any "
            "correction of a card.") in versions
    # What the texts say is what the tool does.
    files = ('\n  - role: "original"\n    path: "10-Corporate/2026-01-15_cap-table_th-91be07.xlsx"'
             '\n    format: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"'
             f'\n    bytes: "20480"\n    sha256: "{SHA256}"')
    name = "2026-01-15_cap-table_th-91be07.md"
    assert [f.code for f in check_card(card(date="2026-01-15", files=files), name)] == ["missing_field:text_status"]
    assert check_card(card(date="2026-01-15", files=files + '\n    text_status: "none"'), name) == []
