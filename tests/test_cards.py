import pytest

import vocab
from cards import Card, CardError, Finding, check_card, parse_card, unescape
from fixtures import SHA256, card, missing_card
from index import index_row

NAME = "2026-06-30_share-purchase-agreement_th-91be07.md"
ORIGINAL_SHA = f'sha256: "{SHA256}"'


def codes(text, file_name=None):
    return [f.code for f in check_card(text, file_name)]


# --- the brief's exact cases -------------------------------------------------

def test_valid_card_has_no_findings():
    assert check_card(card(), "2026-06-30_share-purchase-agreement_th-91be07.md") == []

def test_docs_left_a_value_unquoted():            # Review Focus 5
    codes = [f.code for f in check_card(card().replace('status: "final"', "status: final"))]
    assert codes == ["unquoted_value:status"]

def test_docs_turned_a_list_inline():             # Review Focus 5
    text = card().replace('parties:\n  - "Test Holding B.V."\n  - "Buyer Ltd"', 'parties: ["Test Holding B.V.", "Buyer Ltd"]')
    assert [f.code for f in check_card(text)] == ["flow_list:parties"]

def test_body_escaped_by_docs_still_passes():
    assert check_card(card().replace("## Summary", "\\## Summary").replace("[p.1]", "\\[p.1\\]")) == []

def test_year_only_date_and_its_file_name():
    assert check_card(card(date="2019"), "2019-00-00_akte_th-91be07.md") == []

def test_undated_document():
    assert check_card(card(date="unknown"), "undated_brief_th-91be07.md") == []

def test_missing_placeholder_has_no_files():
    text = card(status="missing", id="th-x261215a", files="[]", date="unknown", title="unknown", language="unknown", filed="2026-12-15")
    assert check_card(text, "2026-12-15_unreadable-scan_th-x261215a.md") == []

def test_garbage_never_raises():
    assert [f.code for f in check_card("\x00\x01 not a card")] == ["no_header"]


# --- one test per rule row ---------------------------------------------------

def test_bom():
    assert codes("\ufeff" + card()) == ["bom"]

def test_crlf():
    assert codes(card().replace("\n", "\r\n")) == ["crlf"]

def test_no_header_when_body_comes_first():
    assert codes("# Title\n\n" + card()) == ["no_header"]

def test_no_header_on_frontmatter():
    text = card().replace("```yaml", "---", 1).replace("\n```\n", "\n---\n", 1)
    assert codes(text) == ["no_header"]

def test_bad_yaml_on_broken_yaml():
    assert "bad_yaml" in codes(card().replace('type: "contract"', 'type: "contract'))

def test_bad_yaml_when_not_a_mapping():
    assert codes('```yaml\n- "a"\n```\n\n## Summary\n\n## History\n') == ["bad_yaml"]

def test_bad_yaml_when_never_closed():
    assert codes(card().replace("\n```\n", "\n", 1)) == ["bad_yaml"]

def test_unquoted_nested_value_is_found():
    found = check_card(card().replace('pages: "12"', "pages: 12"))
    assert [f.code for f in found] == ["unquoted_value:files"]
    assert "pages" in found[0].message

def test_single_quotes_and_empty_values_count_as_unquoted():
    text = card().replace('entity: "Test Holding B.V."', "entity: 'Test Holding B.V.'")
    text = text.replace('filed_by: "keeper"', "filed_by:")
    assert codes(text) == ["unquoted_value:entity", "unquoted_value:filed_by", "missing_field:filed_by"]

def test_empty_flow_list_is_allowed():
    assert codes(card(related="[]")) == []

def test_flow_map_is_a_problem():
    text = card().replace(
        '  - role: "text"\n    path: "50-Contracts/_records/2026-06-30_share-purchase-agreement_th-91be07.text.md"\n    text_status: "text-layer"',
        '  - {role: "text", path: "50-Contracts/_records/x.text.md", text_status: "text-layer"}',
    )
    assert codes(text) == ["flow_list:files"]

def test_missing_required_field():
    assert codes(card(original_held_by=None)) == ["missing_field:original_held_by"]

def test_every_required_field_is_checked():
    assert set(vocab.REQUIRED) <= {c.split(":", 1)[1] for c in codes("```yaml\nref: \"1\"\n```\n") if c.startswith("missing_field:")}

def test_title_en_needed_for_other_languages():
    assert codes(card(language="nl")) == ["missing_field:title_en"]
    assert codes(card(language="nl", title_en="Share purchase agreement")) == []

def test_text_file_needs_text_status():
    assert codes(card().replace('\n    text_status: "text-layer"', "")) == ["missing_field:text_status"]
    assert codes(card().replace('text_status: "text-layer"', 'text_status: " "')) == ["missing_field:text_status"]

# #42: `check` asked for text_status on a text entry only, so a card whose original
# is a Word or Excel file went in without the value a reader goes by.

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
NONE = '\n    text_status: "none"'


def sheet(text_status=NONE, fmt=XLSX, role="original"):
    """A card whose one file is a spreadsheet: ``text_status`` is the entry's last line, written as given."""
    return card(files=(f'\n  - role: "{role}"'
                       '\n    path: "50-Contracts/2026-06-30_share-purchase-agreement_th-91be07.xlsx"'
                       f'\n    format: "{fmt}"'
                       '\n    bytes: "5261"'
                       f'\n    sha256: "{SHA256}"' + text_status))


@pytest.mark.parametrize("fmt", [XLSX, "image/jpeg", "application/msword", "pdf"])
def test_an_original_that_is_not_a_pdf_says_it_has_no_page_marked_text(fmt):
    assert check_card(sheet(fmt=fmt), NAME) == []
    for not_there in ("", '\n    text_status: ""', '\n    text_status: "  "'):
        found = check_card(sheet(not_there, fmt=fmt), NAME)
        assert [f.code for f in found] == ["missing_field:text_status"], not_there
        assert [f.level for f in found] == ["problem"]
        assert "files[0]" in found[0].message and '"none"' in found[0].message and "not a PDF" in found[0].message


@pytest.mark.parametrize("status", ["text-layer", "scan", "partial"])
def test_an_original_that_is_not_a_pdf_cannot_say_it_has_page_marked_text(status):
    found = check_card(sheet(f'\n    text_status: "{status}"'), NAME)
    assert [f.code for f in found] == ["bad_value:text_status"] and [f.level for f in found] == ["problem"]
    assert "files[0]" in found[0].message and '"none"' in found[0].message and status in found[0].message


def test_a_wrong_text_status_on_such_an_original_is_one_finding():
    # Not a word of the vocabulary: still one finding, and it names the one value that is right here,
    # not the vocabulary's four (three of which `check` would refuse next).
    found = check_card(sheet('\n    text_status: "ocr"'), NAME)
    assert [f.code for f in found] == ["bad_value:text_status"]
    assert '"none"' in found[0].message and "'ocr'" in found[0].message and "not a PDF" in found[0].message
    for other in ("scan", "partial", "text-layer", "expected one of"):
        assert other not in found[0].message, other
    assert codes(sheet('\n    text_status: " none "'), NAME) == ["bad_value:text_status"]         # the value, exactly
    assert codes(sheet('\n    text_status:\n      - "none"'), NAME) == ["bad_shape:files"]       # a list: its shape, nothing else
    assert codes(sheet('\n    text_status: "none"', fmt=" "), NAME) == ["no_original"]            # no format: that is the finding
    assert codes(sheet("", fmt=" "), NAME) == ["no_original"]


@pytest.mark.parametrize("fmt", ["application/pdf", "Application/PDF", " application/pdf "])
def test_a_pdf_original_needs_no_text_status_of_its_own(fmt):
    assert check_card(card().replace('format: "application/pdf"', f'format: "{fmt}"'), NAME) == []


@pytest.mark.parametrize("role", sorted(vocab.ROLES - {"original", "text"}))
def test_only_the_original_is_asked_for_it(role):
    # Another file of the record that is not a PDF: the baseline asks nothing of it, and neither does check.
    entry = (f'\n  - role: "{role}"'
             '\n    path: "50-Contracts/2026-06-30_share-purchase-agreement_th-91be07.annex.xlsx"'
             f'\n    format: "{XLSX}"\n    bytes: "5261"\n    sha256: "{SHA256}"')
    assert check_card(card(files=_files() + entry), NAME) == []


def _files() -> str:
    return card().split("files:")[1].split("\n```")[0]


@pytest.mark.parametrize("field", ["type", "status", "access"])
def test_bad_value(field):
    assert codes(card(**{field: "nonsense"})) == [f"bad_value:{field}"]

def test_bad_file_role_and_text_status():
    text = card().replace('role: "text"', 'role: "txt"').replace('"text-layer"', '"ocr"')
    assert codes(text) == ["bad_value:role", "bad_value:text_status"]

def test_unknown_retention_is_a_warning():
    found = check_card(card(retention="deal-20y"))
    assert [(f.level, f.code) for f in found] == [("warning", "unknown_retention")]

@pytest.mark.parametrize("bad", ["TH-91be07", "th-91be0", "th91be07", "th-91BE07", "toolongpfx-91be07", "th-x26121a"])
def test_bad_id(bad):
    assert codes(card(id=bad)) == ["bad_id"]

@pytest.mark.parametrize("good", ["th-91be07a", "a-0123456789abcdef", "th-x261215b"])
def test_good_ids(good):
    assert codes(card(id=good)) == []

@pytest.mark.parametrize("field,value", [
    ("date", "2026-02-30"), ("date", "2026-13"), ("date", "26-06-30"), ("date", "30-06-2026"),
    ("status_as_of", "2026-12"), ("filed", "unknown"), ("filed", "2026-12-32"),
])
def test_bad_date(field, value):
    assert codes(card(**{field: value})) == [f"bad_date:{field}"]

def test_month_precision_date():
    assert codes(card(date="2026-06"), "2026-06-00_spa_th-91be07.md") == []

def test_files_on_missing():
    assert codes(card(status="missing")) == ["files_on_missing"]

def test_no_original_when_files_empty():
    assert codes(card(files="[]")) == ["no_original"]

@pytest.mark.parametrize("change", [
    ('role: "original"', 'role: "source"'),
    ('\n    format: "application/pdf"', ""),
    ('\n    bytes: "48213"', ""),
    (ORIGINAL_SHA, 'sha256: "91be07"'),
])
def test_no_original_when_original_incomplete(change):
    assert codes(card().replace(*change)) == ["no_original"]

@pytest.mark.parametrize("name", ["Summary", "History"])
def test_missing_heading(name):
    assert codes(card().replace(f"## {name}", f"### {name}")) == [f"missing_heading:{name}"]

@pytest.mark.parametrize("name", [
    "2026-06-30_share-purchase-agreement_th-91be07.pdf",
    "2026-06-30_Share-Purchase_th-91be07.md",
    "2026-06-30_share_purchase_th-91be07.md",
    "30-06-2026_spa_th-91be07.md",
    "2026-06-30_spa.md",
    "2026-06-30__th-91be07.md",
    "2026-06-30_" + "a" * 41 + "_th-91be07.md",
])
def test_bad_name(name):
    assert codes(card(), name) == ["bad_name"]

@pytest.mark.parametrize("name", [
    "2026-06-30_spa_th-91be08.md",
    "2026-06-00_spa_th-91be07.md",
    "undated_spa_th-91be07.md",
])
def test_name_mismatch(name):
    assert codes(card(), name) == ["name_mismatch"]

def test_name_on_missing_card_uses_filed_date_not_undated():
    text = card(status="missing", id="th-x261215a", files="[]", date="unknown", filed="2026-12-15")
    assert codes(text, "undated_unreadable-scan_th-x261215a.md") == ["name_mismatch"]

def test_name_not_checked_without_file_name():
    assert codes(card(date="2019")) == []

def _long_summary(text: str, extra: int) -> str:
    return text.replace("## History", "x" * extra + "\n\n## History", 1)


def test_too_big_is_a_warning():
    found = check_card(_long_summary(card(), vocab.CARD_WARN_BYTES))
    assert [(f.level, f.code) for f in found] == [("warning", "too_big")]
    assert "History" in found[0].message


def _long_history(text: str, lines: int) -> str:
    return text + "".join(f"- 2026-12-{1 + n % 28:02d} | keeper | edit | corrected the summary, line {n}\n" for n in range(lines))


@pytest.mark.parametrize("heading", ["## History", "\\#\\# History", "## History  "],
                         ids=["plain", "as-google-docs-saves-it", "trailing-spaces"])
def test_a_long_history_does_not_make_a_card_too_big(heading):
    # The limit is about how much a reader must take in; no keeper should cut a Summary to record a correction.
    text = _long_history(card().replace("## History", heading, 1), 120)
    assert len(text.encode()) > 2 * vocab.CARD_WARN_BYTES
    assert check_card(text) == []


def test_the_size_is_everything_above_the_history_heading():
    text = card()
    above = len(text.split("## History")[0].encode())
    at_limit = _long_history(_long_summary(text, vocab.CARD_WARN_BYTES - above - 2), 50)   # the summary grows by extra + 2 bytes
    assert len(at_limit.split("## History")[0].encode()) == vocab.CARD_WARN_BYTES
    assert check_card(at_limit) == []
    one_more = _long_history(_long_summary(text, vocab.CARD_WARN_BYTES - above - 1), 50)
    assert [f.code for f in check_card(one_more)] == ["too_big"]


def test_a_card_without_a_history_heading_is_measured_whole():
    text = _long_history(card().replace("## History", "History", 1), 120)
    assert [f.code for f in check_card(text)] == ["missing_heading:History", "too_big"]

def test_findings_follow_table_order():
    text = card(type="nonsense", id="bad", date="soon").replace("## History", "History")
    assert codes(text) == ["bad_value:type", "bad_id", "bad_date:date", "missing_heading:History"]


# --- parse_card, unescape, shapes -------------------------------------------

def test_parse_card_returns_header_and_body():
    c = parse_card(card())
    assert isinstance(c, Card)
    assert c.header["id"] == "th-91be07"
    assert c.header["parties"] == ["Test Holding B.V.", "Buyer Ltd"]
    assert c.header["files"][0]["pages"] == "12"
    assert c.body.lstrip().startswith("# Share Purchase Agreement")

def test_parse_card_keeps_unquoted_values_as_text():
    assert parse_card(card().replace('date: "2026-06-30"', "date: 2026-06-30")).header["date"] == "2026-06-30"

@pytest.mark.parametrize("text,code", [
    ("no header here", "no_header"),
    ("", "no_header"),
    ("```yaml\nid: [\n```\n", "bad_yaml"),
    ("```yaml\n\"just a string\"\n```\n", "bad_yaml"),
])
def test_parse_card_errors(text, code):
    with pytest.raises(CardError) as err:
        parse_card(text)
    assert err.value.code == code
    assert str(err.value)

def test_unescape():
    assert unescape(r"\[p.1\] a \| b 1\. \# \_x\_ \*y\*") == "[p.1] a | b 1. # _x_ *y*"
    assert unescape(r"C:\path") == r"C:\path"

def test_finding_is_frozen_and_messages_name_the_field():
    f = check_card(card(type="nonsense"))[0]
    assert isinstance(f, Finding) and f.level == "problem"
    assert "type" in f.message and "contract" in f.message
    with pytest.raises(Exception):
        f.code = "x"

def test_check_never_changes_input_and_never_raises_on_odd_input():
    text = card()
    check_card(text, NAME)
    assert text == card()
    for odd in ["```yaml\n", "```yaml\n```", "```yaml\n&a x: *a\n```\n", "```yaml\nid: !!binary x\n```\n",
                "```yaml\n" + "[" * 5000 + "\n```\n", "```yaml\nfiles: \"x\"\nparties: {}\n```\n",
                "```yaml\nfiles:\n  - \"x\"\n  - [1]\n```\n", "```yaml\nid: [\"a\"]\ndate: [\"b\"]\n```\n",
                "```yaml\ntype: [\"a\"]\nretention: {a: \"b\"}\nfiles:\n  - role: [\"x\"]\n    text_status: {}\n```\n"]:
        assert isinstance(check_card(odd, "x.md"), list)

def test_vocab_values():
    assert vocab.BASELINE == "casa-archive v1"
    assert vocab.STATUSES == {"draft", "final", "superseded", "withdrawn", "missing"}
    assert vocab.ROLES == {"original", "partly-signed", "signed-copy", "source", "translation", "text", "attachment"}
    assert vocab.ACCESS == {"normal", "restricted"}
    assert vocab.TEXT_STATUSES == {"text-layer", "scan", "partial", "none"}
    assert vocab.RETENTION == {"permanent", "entity-life", "admin-7y", "realestate-10y", "private-5y", "review"}
    assert len(vocab.TYPES) == 24 and {"deed", "contract", "other", "registry-extract"} <= vocab.TYPES


# --- a key written twice, field shapes, file paths ---------------------------

def reshape(field: str, yaml_value: str, text: str | None = None) -> str:
    """The fixture card with one header field's value replaced by raw YAML
    (the field is added before ``files`` when the card does not have it)."""
    lines = (text or card()).split("\n")
    at = next((i for i, line in enumerate(lines) if line.startswith(f"{field}:")), None)
    if at is None:
        at = lines.index("files:")
        lines.insert(at, "")
    end = at + 1
    while lines[end].startswith(" "):       # the old value's own lines, when it was a list
        end += 1
    lines[at:end] = [f"{field}:{yaml_value}"]
    return "\n".join(lines)


def test_a_key_written_twice_is_a_problem():
    # PyYAML keeps the last one silently: a person's "withdrawn" would vanish.
    found = check_card(card().replace('status: "final"\n', 'status: "withdrawn"\nstatus: "final"\n'))
    assert [f.code for f in found] == ["duplicate_key:status"]
    assert found[0].level == "problem" and "status" in found[0].message


def test_a_key_written_twice_in_a_file_entry_is_a_problem():
    text = card().replace('    format: "application/pdf"\n',
                          '    format: "application/pdf"\n    path: "elsewhere.pdf"\n')
    found = check_card(text)
    assert [f.code for f in found] == ["duplicate_key:path"] and "files[0].path" in found[0].message


def test_the_same_key_in_two_file_entries_is_not_written_twice():
    assert card().count("    path: ") == 2 and codes(card()) == []


@pytest.mark.parametrize("shape", ['\n  - "Share Purchase Agreement"', '\n  en: "Share Purchase Agreement"'],
                         ids=["list", "map"])
@pytest.mark.parametrize("field", vocab.ONE_VALUE)
def test_a_one_value_field_written_as_a_list_or_a_map(field, shape):
    found = check_card(reshape(field, shape))
    assert [f.code for f in found] == [f"bad_shape:{field}"]      # one slip, one finding
    assert found[0].level == "problem" and field in found[0].message


@pytest.mark.parametrize("field", vocab.LIST_FIELDS)
@pytest.mark.parametrize("shape", [
    ' "Buyer Ltd"',                              # one value where a list belongs
    '\n  buyer: "Buyer Ltd"',                    # a map
    '\n  - "Buyer Ltd"\n  -\n    - "nested"',    # a list inside the list
    '\n  - "Buyer Ltd"\n  - name: "nested"',     # a map inside the list
    '\n  - "Buyer Ltd"\n  - " "',                # an item with nothing in it
], ids=["one-value", "map", "list-in-list", "map-in-list", "blank-item"])
def test_a_list_field_that_is_not_a_list_of_plain_values(field, shape):
    found = check_card(reshape(field, shape))
    assert [f.code for f in found] == [f"bad_shape:{field}"] and field in found[0].message


def test_list_fields_may_be_empty_or_left_out():
    assert codes(card(parties="[]", replaces="[]")) == [] and codes(card(parties=None)) == []


def test_a_file_entry_that_is_not_a_block_of_fields():
    found = check_card(reshape("files", '\n  - "50-Contracts/x_th-91be07.pdf"'))
    assert [f.code for f in found] == ["bad_shape:files", "no_original"] and "files[0]" in found[0].message


def test_a_file_entry_field_that_is_not_one_value():
    found = check_card(card().replace('    pages: "12"', '    pages:\n      - "12"'))
    assert [f.code for f in found] == ["bad_shape:files"] and "files[0].pages" in found[0].message
    assert codes(card().replace('role: "text"', 'role:\n      - "text"')) == ["bad_shape:files"]


def test_a_field_the_baseline_does_not_name_is_left_to_the_guide():
    assert codes(reshape("signatories", '\n  - "A. Example"')) == []


def test_a_title_of_spaces_is_missing():
    assert codes(card(title=" ")) == ["missing_field:title"]


@pytest.mark.parametrize("change", [
    ('\n    path: "50-Contracts/_records/2026-06-30_share-purchase-agreement_th-91be07.text.md"', ""),
    ('    path: "50-Contracts/_records/', '    typo: "50-Contracts/_records/'),
    ('    path: "50-Contracts/_records/2026-06-30_share-purchase-agreement_th-91be07.text.md"', '    path: ""'),
])
def test_every_file_entry_needs_a_path(change):
    found = check_card(card().replace(*change))
    assert [f.code for f in found] == ["missing_field:files"]
    assert "files[1]" in found[0].message and "path" in found[0].message


def test_an_original_without_a_path():
    text = card().replace('\n    path: "50-Contracts/2026-06-30_share-purchase-agreement_th-91be07.pdf"', "")
    assert codes(text) == ["missing_field:files"]         # one slip, one finding


# --- what a files entry must be ------------------------------------------------

@pytest.mark.parametrize("change", [
    ('role: "text"', 'role: ""'),
    ('role: "text"', 'role: "  "'),
    ('role: "text"', 'kind: "text"'),
], ids=["empty", "blank", "another-key"])
def test_every_file_entry_needs_a_role(change):
    # With no role nothing said which vocabulary or which other fields the entry needs.
    found = check_card(card().replace(*change).replace('\n    text_status: "text-layer"', ""))
    assert [f.code for f in found] == ["missing_field:files"]
    assert "files[1]" in found[0].message and "role" in found[0].message


@pytest.mark.parametrize("folder", ["50-Contracts/", "50-Contracts\\\\", "/", "50-Contracts/ "])
@pytest.mark.parametrize("entry", [0, 1])
def test_a_path_that_is_only_a_folder_names_no_file(folder, entry):
    old = [line for line in card().split("\n") if line.startswith("    path: ")][entry]
    text = card().replace(old, f'    path: "{folder}"')
    found = check_card(text)
    assert [f.code for f in found] == ["missing_field:files"]
    assert f"files[{entry}]" in found[0].message and "name" in found[0].message
    assert row_cells(text) is None


def test_an_original_is_complete_or_it_is_reported_where_it_stands():
    found = check_card(card().replace('\n    bytes: "48213"', '\n    bytes: " "'))
    assert [f.code for f in found] == ["no_original"] and "files[0]" in found[0].message and "bytes" in found[0].message


# Every required value, in every way it can fail to be there. One test for the
# whole class: two review rounds each found one more key the checks let through.

ORIGINAL = {"role": "original", "path": "50-Contracts/2026-06-30_share-purchase-agreement_th-91be07.pdf",
            "format": "application/pdf", "bytes": "48213", "sha256": SHA256}
TEXT = {"role": "text", "path": "50-Contracts/_records/2026-06-30_share-purchase-agreement_th-91be07.text.md",
        "text_status": "text-layer"}
NOT_THERE = {"missing": None, "empty": ' ""', "blank": ' "  "', "a list": '\n{pad}- "x"', "a map": '\n{pad}x: "y"'}
REQUIRED = list(vocab.REQUIRED) + [f"original.{key}" for key in ORIGINAL] + [f"text.{key}" for key in TEXT]


def lacking(where: str | None, how: str | None) -> str:
    """The fixture card with one required value not there. ``where`` is a
    header field, or ``original.key`` / ``text.key`` for a key of that entry
    in ``files``; ``how`` is a key of NOT_THERE. With None, the card whole."""
    entries = {"original": {k: f' "{v}"' for k, v in ORIGINAL.items()}, "text": {k: f' "{v}"' for k, v in TEXT.items()}}
    top = None
    if where is not None:
        entry, _, key = where.rpartition(".")
        value = NOT_THERE[how] and NOT_THERE[how].format(pad="      " if entry else "  ")
        if not entry:
            top = (key, value)
        elif value is None:
            del entries[entry][key]
        else:
            entries[entry][key] = value
    files = "".join("\n  - " + "\n    ".join(f"{k}:{v}" for k, v in e.items()) for e in entries.values())
    text = card(files=files)
    if top is None:
        return text
    return card(**{top[0]: None}) if top[1] is None else reshape(top[0], top[1], text)


def row_cells(text: str) -> list[str] | None:
    """The cells of the card's index row, or None when the card is refused one."""
    try:
        return [cell.strip() for cell in index_row(text).strip("|").split("|")]
    except CardError:
        return None


def whole(cells: list[str]) -> bool:
    """ID, Date, Title, Type, Status and File all hold something (Parties may be empty)."""
    return len(cells) == 7 and all(cells[i] for i in (0, 1, 2, 3, 4, 6))


@pytest.mark.parametrize("how", NOT_THERE)
@pytest.mark.parametrize("where", REQUIRED)
def test_a_required_value_that_is_not_there_is_a_problem_and_no_row_has_an_empty_cell(where, how):
    for sound in (lacking(None, None), missing_card()):
        assert check_card(sound) == [] and whole(row_cells(sound))
    text = lacking(where, how)
    assert [f for f in check_card(text) if f.level == "problem"], "check reports no problem"
    cells = row_cells(text)
    assert cells is None or whole(cells), "index_row gave a row with an empty cell"


# --- no anchors or aliases ------------------------------------------------------

def test_an_alias_used_as_a_key_cannot_hide_a_key_written_twice():
    # The loader reads "*s" as "status" and keeps the second value: "withdrawn" would vanish.
    text = card().replace('status: "final"\n', '&s status: "withdrawn"\n*s : "final"\n')
    assert parse_card(text).header["status"] == "final"
    found = check_card(text)
    assert [f.code for f in found] == ["bad_yaml"] and "anchor" in found[0].message and found[0].level == "problem"
    assert row_cells(text) is None


@pytest.mark.parametrize("change", [
    ('entity: "Test Holding B.V."', 'entity: &e "Test Holding B.V."'),
    ('entity: "Test Holding B.V."\noriginal_held_by: "this file"', 'entity: &e "Test Holding B.V."\noriginal_held_by: *e'),
    ('parties:\n', 'parties: &p\n'),
    ('  - role: "text"\n', '  - &t\n    role: "text"\n'),
    ('filed_by: "keeper"', '&k filed_by: "keeper"'),
], ids=["on-a-value", "alias-as-a-value", "on-a-list", "on-a-file-entry", "on-a-key"])
def test_a_header_with_an_anchor_or_an_alias_is_a_problem(change):
    assert change[0] in card()
    assert codes(card().replace(*change)) == ["bad_yaml"]


def test_file_entries_are_numbered_as_written():
    # The entry that is not a block still counts: the text entry is files[2].
    files = card().split("files:")[1].split("\n```")[0]
    assert files.count("- role:") == 2
    text = reshape("files", '\n  - "stray"' + files.replace('\n    text_status: "text-layer"', ""))
    found = {f.code: f.message for f in check_card(text)}
    assert set(found) == {"bad_shape:files", "missing_field:text_status"}
    assert "files[0]" in found["bad_shape:files"] and "files[2]" in found["missing_field:text_status"]


def test_vocab_names_every_field_of_the_baseline_table_once():
    assert not set(vocab.ONE_VALUE) & set(vocab.LIST_FIELDS)
    assert set(vocab.REQUIRED) - {"files"} <= set(vocab.ONE_VALUE)


def test_the_bad_name_message_uses_the_skills_placeholder_notation():
    message = check_card(card(), "wrong.pdf")[0].message
    assert "{date}_{slug}_{id}.md" in message and "<" not in message


def with_copy(role="partly-signed"):
    return card().replace('files:\n', f'''files:
  - role: "{role}"
    path: "50-Contracts/2026-06-30_share-purchase-agreement_th-91be07.{role}.pdf"
    format: "application/pdf"
    bytes: "41000"
    sha256: "{'a' * 64}"
''')


@pytest.mark.parametrize("role", ["partly-signed", "signed-copy"])
def test_signed_stages_and_old_signed_copies_are_readable(role):
    assert check_card(with_copy(role)) == []


def test_an_old_signed_copy_with_role_and_path_only_still_has_its_row():
    # Cards written before 0.3.0 may list a signed copy without its file details.
    text = card().replace('files:\n', '''files:
  - role: "signed-copy"
    path: "50-Contracts/2026-06-30_share-purchase-agreement_th-91be07.signed-copy.pdf"
''')
    assert check_card(text) == []
    assert "2026-06-30_share-purchase-agreement_th-91be07.pdf" in index_row(text)


def test_two_originals_are_a_problem():
    finding, = check_card(with_copy("original"))
    assert (finding.level, finding.code) == ("problem", "multiple_originals")


@pytest.mark.parametrize("field", ["sha256", "format", "bytes"])
def test_a_stage_needs_its_own_file_details(field):
    text = with_copy()
    line = next(line for line in text.splitlines() if line.startswith(f"    {field}:"))
    finding, = check_card(text.replace(line + "\n", "", 1))
    assert finding.level == "problem" and finding.code == "incomplete_stage"
    assert field in finding.message


def test_a_stage_needs_a_full_hash():
    assert codes(with_copy().replace("a" * 64, "a" * 63)) == ["incomplete_stage"]


def event(verb, note):
    return f"- 2026-12-19 | specialist:law | {verb} | {note}\n"


def test_changes_close_in_order_and_only_for_their_own_verb():
    start = event("move", "under way: to identity")
    end = event("move", "done: in identity")
    text = card() + end + start + event("edit", "done: corrected") + event("file", "later")
    warning = Finding("warning", "change_unfinished",
                      "History: a move change is under way and not done; finish it before anything else "
                      "changes this card (SKILL, A change in several writes)")
    assert check_card(text) == [warning]
    assert check_card(text + end) == []
    assert check_card(text + start) == [warning]
    assert check_card(text + start + end) == [warning]
    assert check_card(text + start + end + end) == []
    assert codes(text + event("rename", "under way: date")) == ["change_unfinished"] * 2


def test_only_history_counts_and_docs_can_escape_it():
    start = event("trash", "under way: take out")
    text = card().replace("## History", start + r"\## History")
    assert check_card(text) == []
    escaped = (text + start).replace("|", r"\|")
    assert codes(escaped) == ["change_unfinished"]
    assert check_card(escaped + event("trash", "done: removed").replace("|", r"\|")) == []


@pytest.mark.parametrize("status, replaced_by", [
    ("draft", None),
    ("superseded", '\n  - "th-abc123"'),
])
def test_a_kept_draft_has_a_row_even_after_it_is_replaced(status, replaced_by):
    files = ('\n  - role: "original"'
             '\n    path: "50-Contracts/2026-06-30_share-purchase-agreement_th-91be07.docx"'
             '\n    format: "application/vnd.openxmlformats-officedocument.wordprocessingml.document"'
             '\n    bytes: "16244"'
             f'\n    sha256: "{SHA256}"'
             '\n    text_status: "none"')
    text = card(status=status, replaced_by=replaced_by, files=files).split("## Summary")[0] + (
        "## Summary\n\nA draft with blank signature blocks. It proposes a sale of all shares in Target B.V.\n\n"
        "## History\n\n- 2026-12-14 | keeper | file | the operator asked to keep this draft\n")
    assert check_card(text, NAME) == []
    row = index_row(text)
    assert f" | {status} | " in row and row.endswith("th-91be07.docx |")


def test_an_old_card_with_a_source_file_has_a_row():
    text = card().replace('files:\n', '''files:
  - role: "source"
    path: "50-Contracts/2026-06-30_share-purchase-agreement_th-91be07.docx"
''')
    assert check_card(text, NAME) == []
    assert index_row(text).endswith("th-91be07.pdf |")


def test_a_missing_card_that_mentions_an_unsigned_text_has_a_row():
    text = missing_card().split("## Summary")[0] + (
        "## Summary\n\nThe operator says the agreement was signed. An unsigned text was seen in the legacy "
        "folder on 2026-12-14 and was not filed.\n\n"
        "## History\n\n- 2026-12-14 | keeper | file | signed agreement missing\n")
    assert check_card(text) == []
    row = index_row(text)
    assert " | missing | " in row and " | missing: " in row
