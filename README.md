# casa-plugin-archive

Lets the assistant keep a document archive for you in Google Drive. The assistant is a Casa agent: the resident (the main assistant, the one you talk to) or a specialist (an agent the resident hands focused work to). You hand it a document and it is filed: the original is kept and locked, a short record card says what the document is, and an index lists it. You get one short message back, saying where it went. Ask a question later and the answer cites the document and the page, and says so when it rests on a scanned page that could be misread.

The plugin is a skill plus six small tools. The skill tells the assistant how an archive is laid out and how to file, read and tidy it. The tools do the mechanical parts: reading a PDF, showing a page, and checking the cards the assistant writes. The plugin never touches Drive itself; the assistant reaches Drive through the Google Drive plugin.

No setup: no credentials, no sign-in, no environment variables to configure.

## Prerequisites

- **An `amd64` Home Assistant host.** The PDF library in `server/vendor/` ships compiled code for CPython 3.11 on linux x86_64 only, so on `aarch64` the plugin's server cannot start (see Licence).
- **The [Google Drive plugin](https://github.com/bonzanni/casa-plugin-google-drive), installed and connected.** An agent that keeps an archive (files documents into it) needs the Drive plugin with its `edit` profile. An agent that only reads from an archive needs its `read` profile. From Drive plugin 0.4.0, `read_file_content` offers `find` and `heading`, with which the assistant finds the page a phrase is on in one call; with an older version it reads the text copy through, which works and takes longer.
- An assistant that can see images returned by a tool: it reads scanned pages from the page image.

## Install

There are two ways.

**For the resident:** ask the assistant, for example: *"Install the archive plugin from bonzanni/casa-plugin-archive for the assistant."* The configurator (the Casa agent that changes Casa's own settings, plugins included) installs the plugin and assigns it.

**For a specialist:** the specialist's manifest lists the plugin in its `dependencies` as a `plugin/implementation`, with a `source` of type `github`. That entry names the repository (`bonzanni/casa-plugin-archive`), the ref (a release tag, for example `v0.1.1`) and the exact commit as `revision` (`git:` followed by the 40-character commit id), next to the usual `identifier` and `digest`. Casa then installs the plugin together with the specialist. Until bonzanni/ha-casa-app#1803 is fixed, this route fails at install; the resident's route works.

Either way, the agent also needs the Drive plugin, as above.

## How it is used

An archive is a folder in Drive with a `GUIDE.md`, an `INDEX.md` for each section, and a `_records/` folder of record cards. One agent, named in the `GUIDE.md`, is the archive's keeper: the only agent that files into it, edits it and tidies it. Every other agent only reads.

Filing starts when you ask for it, in your own words. A file sent in chat with no message starts nothing. When you do ask, the keeper:

1. **Takes the document in.** It copies the file to the archive's `_inbox/` folder on Drive.
2. **Reads it.** It makes a text copy of the PDF, page by page. Where a page is a scan, the text copy keeps nothing a machine read from it (not the scanner's hidden text, not an older OCR text, not Google's reading): the assistant reads the page from its image itself, every figure twice, and writes it out. It also looks at the other pages the plugin points out, each with its reason, and at pages that carry a small picture; where the picture differs from the PDF's text, the picture decides. It works out what the document is (title, date, type, section) and writes only what it has read where it stands: who signed from the signature pages as images, the parties from the parties clause, the date from the document's own date line.
3. **Files and locks the original.** The original is renamed to its date, a short name and its id (for example `2026-06-30_share-purchase-agreement_th-91be07.pdf`), moved into its section and made read-only. It is never changed or deleted afterwards.
4. **Writes the rest.** The text copy, the record card, the new row in the section's `INDEX.md` and one line in the month's log. The card is checked by the plugin before it is saved, and read once more against the page images before you are told.
5. **Tells you, once, briefly.** For example: *"Filed: Share purchase agreement, Test Holding B.V. → 50-Contracts (2 pages). p.2 is faint: the date reads 30 June but could be 3 June."*

It asks you only when it cannot tell and the answer changes what it does, for example which section a document belongs in, or whether it replaces an earlier one.

Four rules hold in every archive: originals are never altered or deleted; retention only gets longer, never shorter; deleting anything needs your yes in chat; and what matters about a document is written in a file, not only in Drive features such as colours or comments.

Reading goes the other way: from the index, to the card, to the text copy or the original. Answers cite the document by its id and page, like `(th-91be07 p.4 clause 4)`.

## Tools

| Tool | Description |
|---|---|
| `read_reference` | Open one of the skill's reference files: the baseline rules, how to define a new archive, the `GUIDE.md` and `README.md` templates, the changelog, how to convert an old folder |
| `pdf_to_text` | Make a page-marked text copy of a PDF, keeping no text a scanner stored with its picture of a page; list the pages worth looking at with the reason for each, and the pages with small images |
| `page_image` | Show one page of a PDF as an image (at up to 200 dpi), or its top or bottom half for small print (at up to 300 dpi), beside its text if there is a text copy |
| `set_page_text` | Write one page of a text copy as the assistant read it from the page image, or give the copy its final name |
| `check` | Check a record card or an `INDEX.md` for mechanical problems before it is saved, or after a person edited it; warn about a card over 4,096 bytes without its History, and about index lines Markdown shows otherwise than they are read |
| `index_row` | Make a record card's row for its section's `INDEX.md` from the whole card, so the row says exactly what the card says |

## Known limits

- **`amd64` only,** because the PDF library ships compiled code.
- **The agent that keeps an archive runs plugin 0.1.1 or later.** Version 0.1.0 kept a scanner's own reading of a page as that page's text; an agent still on it may read an archive and should not file into one.
- **PDFs get a page-marked text copy; other files do not.** A photo, a Word file or a spreadsheet is filed and locked the same way, but its card says it has no text copy, and the assistant reads it through Drive as best it can.
- **There is no OCR engine, and no machine's reading is kept.** A scanned page is read by the assistant itself from the page image. It can misread, so such a page is marked as read from its image, and answers that rest on it say so. Where a page holds hidden text, or at least half of its text lies under a picture (how scanners store their own reading), the plugin keeps none of that page's text; it cannot tell every other way a PDF's text can differ from its picture, which is why the assistant looks at the pages it points out and goes by the picture.
- **The assistant cannot open a text copy at its handoff path** with its own file tool (bonzanni/ha-casa-app#1804). It reads a text copy through Drive once it is uploaded, or a page at a time beside its image.
- **A chat attachment over 8 MB** cannot be passed on by chat. Put it in the archive's `_inbox/` folder on Drive yourself and ask the assistant to file it.
- **A document too large to download** is not filed unread: the assistant writes a card that says what the document appears to be and where it sits, and tells you.

## Not legal advice

The archive's retention guidance (how long to keep which kind of document) is a filing aid. It is **not legal advice**. Check the periods that apply to you, and let an archive keep a document longer than the guidance says if your situation needs it.

## Licence

[AGPL-3.0-or-later](LICENSE) for this plugin's own code (`server/*.py`, `skills/`, `scripts/`, `tests/` and the manifests). The AGPL is needed because the plugin uses PyMuPDF.

`server/vendor/` vendors the plugin's Python dependencies so it runs without a network install step:

- **PyMuPDF 1.28.2**, under the GNU AGPL (dual-licensed by Artifex with a commercial licence). Its licence text is in `server/vendor/pymupdf-1.28.2.dist-info/COPYING`; its source is at https://github.com/pymupdf/PyMuPDF/tree/1.28.2.
- The other vendored packages remain under their own licences (MIT, BSD, Apache-2.0 and others); each ships its licence text in its `*.dist-info/` directory.

`server/VENDORED.md` records where each vendored file came from.

**Platform constraint:** `server/vendor/` contains compiled modules built for **CPython 3.11 on linux x86_64**. The vendored tree will not import on another Python version or architecture, so a deployment or fork targeting anything else must re-vendor it from `server/requirements.txt` (`scripts/vendor.sh`).

## Development

Tests run against the vendored tree with CPython 3.11:

```
uv run --python 3.11 --with pytest==8.3.4 --no-project python -m pytest tests -q
python scripts/check_tracked_files.py
```

The second command fails if a PDF or image file is tracked anywhere outside `server/vendor/` (by extension or by its first bytes). Test documents are generated in `tests/fixtures.py`, so a tracked one is most likely a real document committed by accident. It does not check text files for personal data.

CI runs both on every pull request and push to main. On a push to main that passes, it publishes the version in `.claude-plugin/plugin.json` as the latest GitHub release, under a tag made of `v` and that version (for example `v0.1.0`), which it creates at that commit. Bumping the version and merging it to main is the whole release procedure; an unchanged version does nothing.
