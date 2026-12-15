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
