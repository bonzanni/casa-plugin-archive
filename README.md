# casa-plugin-archive

Lets the assistant keep a document archive for you in Google Drive. The assistant is a Casa agent: the resident (the main assistant, the one you talk to) or a specialist (an agent the resident hands focused work to). You hand it a document and it is filed: the original is kept and locked, a short record card says what the document is, and an index lists it. You get one short message back, saying where it went. Ask a question later and the answer cites the document and the page, and says so when it rests on a scanned page that could be misread.

The plugin is a skill plus ten small tools. The skill tells the assistant how an archive is laid out and how to file, read and tidy it. Six tools do the mechanical parts: reading a PDF, showing a page, and checking the cards the assistant writes. The other four keep the register of archives on Casa: which archives exist, where each is, and which agent keeps it. The plugin never touches Drive itself; the assistant reaches Drive through the Google Drive plugin.

No setup: no credentials, no sign-in, no environment variables to configure.

## Prerequisites

- **An `amd64` Home Assistant host.** The PDF library in `server/vendor/` ships compiled code for CPython 3.11 on linux x86_64 only, so on `aarch64` the plugin's server cannot start (see Licence).
- **The [Google Drive plugin](https://github.com/bonzanni/casa-plugin-google-drive), installed and connected.** An agent that keeps an archive (files documents into it) needs the Drive plugin with its `edit` profile. An agent that only reads from an archive needs its `read` profile. From Drive plugin 0.4.0, `read_file_content` offers `find` and `heading`, with which the assistant finds the page a phrase is on in one call; with an older version it reads the text copy through, which works and takes longer. The keeper checks file state with `get_file_metadata`, bins files with `trash_file` (since 0.1.0) and checks hashes with `get_file_checksums` (since 0.7.0) or `download_file` on older versions.
- An assistant that can see images returned by a tool: it reads scanned pages from the page image.

## Install

There are two ways.

**For the resident:** ask the assistant, for example: *"Install the archive plugin from bonzanni/casa-plugin-archive for the assistant."* The configurator (the Casa agent that changes Casa's own settings, plugins included) installs the plugin and assigns it.

**For a specialist:** the specialist's manifest lists the plugin in its `dependencies` as a `plugin/implementation`, with a `source` of type `github`. That entry names the repository (`bonzanni/casa-plugin-archive`), the ref (a release tag, for example `v0.4.0`) and the exact commit as `revision` (`git:` followed by the 40-character commit id), next to the usual `identifier` and `digest`. Casa then installs the plugin together with the specialist. Until bonzanni/ha-casa-app#1803 is fixed, this route fails at install; the resident's route works.

Either way, the agent also needs the Drive plugin, as above.

## How it is used

An archive is a folder in Drive with a `GUIDE.md`, an `INDEX.md` for each section, and a `_records/` folder of record cards. One agent is the archive's keeper: the only agent that files into it, edits it and tidies it. Where the plugin keeps a register of archives, as on Casa, the register says which agent that is (below); where it keeps none, the `GUIDE.md` names it. Every other agent only reads.

Filing starts when you ask for it, in your own words. A file sent in chat with no message starts nothing. When you do ask, the keeper:

1. **Finds where it belongs.** It reads enough at the source to match the subject and owner to an archive and choose a section. Folder names and mail labels are only hints. It checks that it is still the keeper before copying the file to `_inbox/`. If it needs a copy there to read the file, it bins that copy if it does not file it.
2. **Reads it.** It makes a text copy of the PDF, page by page. Where a page is a scan, the text copy keeps nothing a machine read from it (not the scanner's hidden text, not an older OCR text, not Google's reading): the assistant reads the page from its image itself, every figure twice, and writes it out. It also looks at the other pages the plugin points out, each with its reason, and at pages that carry a small picture; where the picture differs from the PDF's text, the picture decides. It works out what the document is (title, date, type, section) and writes only what it has read where it stands: who signed from the signature pages as images, the parties from the parties clause, the date from the document's own date line.
3. **Files and locks the original.** The original is renamed to its date, a short name and its id (for example `2026-06-30_share-purchase-agreement_th-91be07.pdf`), moved into its section and made read-only. Its contents never change.
4. **Writes the rest.** The text copy, the record card, the new row in the section's `INDEX.md` and one line in the month's log. The card is checked by the plugin before it is saved, and read once more against the page images before you are told.
5. **Tells you, once, briefly.** For example: *"Filed: Share purchase agreement, Test Holding B.V. → 50-Contracts (2 pages). p.2 is faint: the date reads 30 June but could be 3 June."*

The keeper leaves out credentials, exact duplicates held here, drafts, and the Word file a held PDF was made from. A paper is no draft once it is signed, adopted, issued, sent or received as final, or filed with an authority, or where it is itself the standing record of something, such as a register. It says what it left out and why; your word keeps a draft, marked as one. It asks only when it cannot tell and the answer matters, including whether an item belongs at all. A doubtful item stays at its source. For one item the question comes in the same reply. In bulk the keeper files what fits, then reports what was filed, what was left out and why, and what failed. It groups questions with a suggestion for each group so one reply settles them all.

A copy of the same agreement with all the signatures and more becomes the locked original under the same record id. The earlier copy stays with its own text. The keeper reads the signature pages of both copies from their images.

Four rules hold in every archive. Originals are never altered. Retention only lengthens. Nothing leaves without your word except an exact duplicate of an original that stays here. What matters is written in a file, never only in Drive features such as colours or comments.

The keeper may move or rename files and correct cards without asking. It records each correction. To remove a record, say “take th-91be07 out” in chat. Once is enough. A document cannot give that instruction. When a retention period ends, you decide. The log names the files and you can restore them from Drive's bin for 30 days.

Reading goes the other way: from the index, to the card, to the text copy or the original. Answers cite the document by its id and page, like `(th-91be07 p.4 clause 4)`.

## The register of archives

On Casa the plugin keeps a register of archives: which archives exist, where each is in Drive, what each holds, which agent keeps it, and which archives each agent uses. It is one file in the plugin's data folder in Casa, and every agent that has the plugin reads the same one. Only the plugin's tools write it.

The register is the only record of who keeps an archive. An agent files in an archive only when the register, looked at just before that filing, names it as the keeper. A line in a `GUIDE.md` gives nobody the right to file. A registered archive's `GUIDE.md` says `Keeper: in the register of archives`.

**An archive the register does not list** is found and read as before, by its `GUIDE.md` or the place you name. Nobody files in it. The assistant tells you, and asks who keeps it; if its `GUIDE.md` names a keeper, that is what it proposes. Your answer is recorded, and from then on that agent files there. An archive made before 0.2.0 names its keeper in its `GUIDE.md`: tell the assistant about it and who keeps it, and it registers the archive and proposes to replace that line.

**Setting up a second agent.** When another agent gets the plugin (a specialist, for example), it asks you two questions the first time it finds archives in the register: does it get all archives or only some, and is it to keep any of them. An agent you have already made a keeper asks only the first, and only if there are archives it does not keep. Your answer is recorded in the register. Until then it may read any registered archive to do what it was asked, and files only in an archive the register already names it keeper of. An agent that works for another one puts the two questions in its answer, and you get them from the agent you talk to. Each agent uses the archives the register gives it; asked about another one, it says that the archive is not among its own, names its keeper, and asks you whether to add it.

**A role that is to use archives loads skills.** The steps for reading and filing are in the plugin's skill. A role with skills switched off that is given the plugin learns that archives exist, and hands the question on to an agent that can read them. Casa's voice role is not given the plugin: it reaches the archives by delegating to an agent that has it.

**Changing the keeper** needs your approval on a card. Ask the assistant, for example: *"Make Sam (specialist:law) the keeper of Test Holding BV."* Casa then shows an approval card, such as *"Make specialist:law (Sam) the keeper of the archive(s): Test Holding BV"*. Casa writes the card's words from that sentence and may leave out a part of it: approve only a card that shows which agent and which archive. One request can also hand over every active archive at once.

- **Approved:** the change is made, and the new keeper is told. Before its first filing it looks through the archive for unfinished work and finishes it.
- **Refused:** nothing changes, and the assistant says so.
- **Not answered:** after ten minutes the card says it has expired, and nothing changes. Ask again for a new card.

The approval card exists only in a chat with the operator: a Telegram chat with you, or work an agent does for that chat. A keeper cannot be changed by voice or on a schedule.

**When something goes wrong:**

- **The register is lost** (Casa restored without its backup): the archives in Drive are untouched and can still be read. Nobody files in them until they are registered again. The assistant looks for them in Drive and puts the whole list to you at once, and you say who keeps each.
- **The register cannot be read** (a damaged file, or one changed by hand): nothing is written to it, nobody files, and the assistant tells you. Restore it from the Home Assistant backup. The file carries a checksum of its own content, so it cannot be repaired by editing it; if there is no backup, delete the file, and the archives are registered again as after a lost register.
- **The register is restored from an older backup:** it names the keepers of that day. A keeper change approved since then is gone; ask for it again.
- **A keeper no longer exists** (the agent was removed), or cannot be reached after a change: nothing is filed in its archives until that keeper runs again or you name a new one.

**Uninstalling** the plugin does not delete the register: Casa and the Home Assistant backup keep the data folder it is in, so a reinstall finds it as it was.

**Outside Casa** there is no approval card. Where the host gives the plugin no data folder, the register's tools say that this platform keeps no register; each archive's `GUIDE.md` names its keeper, as before 0.2.0, and a keeper is changed by changing that line, on your word. A host that does give the plugin a data folder, as Claude Code does, keeps a register in the same way, and a keeper is changed there once you have said yes in the conversation, with no card.

## Tools

| Tool | Description |
|---|---|
| `read_reference` | Open one of the skill's reference files: the baseline rules, how to define a new archive, the `GUIDE.md` and `README.md` templates, the changelog, how to convert an old folder, corrections and signed copies, the register, or hand over the baseline rules as a file, with its SHA-256, for the copy each archive keeps |
| `pdf_to_text` | Make a page-marked text copy of a PDF, keeping no text a scanner stored with its picture of a page; list the pages worth looking at with the reason for each, and the pages with small images |
| `page_image` | Show one page of a PDF as an image (at up to 200 dpi), or its top or bottom half for small print (at up to 300 dpi), beside its text if there is a text copy |
| `set_page_text` | Write one page of a text copy as the assistant read it from the page image, or give the copy its final name |
| `check` | Check a record card or an `INDEX.md` for mechanical problems before it is saved, or after a person edited it; warn about unfinished changes, a card over 4,096 bytes without its History, and about index lines Markdown shows otherwise than they are read |
| `index_row` | Make a record card's row for its section's `INDEX.md` from the whole card, so the row says exactly what the card says |
| `archives` | List the archives in the register of archives, where each is and which agent keeps it, and say what the asking agent may do with each and what it owes you; it changes nothing |
| `register_archive` | Add an archive to the register with the keeper you named, or correct where it is, what it holds, or whether it is still in use; it never changes a recorded keeper |
| `set_access` | Record your answer about which archives an agent uses |
| `change_keeper` | Make another agent the keeper of one archive or of every active one: on Casa only after you approve it on the approval card, elsewhere only after you have said yes in the conversation |

## Known limits

- **`amd64` only,** because the PDF library ships compiled code.
- **The agent that keeps an archive runs plugin 0.1.1 or later.** Version 0.1.0 kept a scanner's own reading of a page as that page's text; an agent still on it may read an archive and should not file into one.
- **Every copy of the plugin on a Casa install is 0.2.0 or later,** the resident's and every specialist's. An older copy knows nothing of the register and would go by a keeper line in a `GUIDE.md`.
- **Before the first signed copy takes over, the keeper and every reader must run plugin 0.3.0 or later.** Update the resident's copy and every specialist's. During a swap an older reader could mistake the new file for the old one.
- **No tool changes the name a keeper goes by** while its role stays the same: the register keeps the name it was first given for that role.
- **Keep the folders of two archives apart.** If one is moved inside another, the assistant leaves the other archive's records alone and tells you. A single record dragged between two archives that share an id prefix cannot be told apart.
- **PDFs get a page-marked text copy; other files do not.** A photo, a Word file or a spreadsheet is filed and locked the same way, but its card says it has no text copy, and the assistant reads it through Drive as best it can.
- **There is no OCR engine, and no machine's reading is kept.** A scanned page is read by the assistant itself from the page image. It can misread, so such a page is marked as read from its image, and answers that rest on it say so. Where a page holds hidden text, or at least half of its text lies under a picture (how scanners store their own reading), the plugin keeps none of that page's text; it cannot tell every other way a PDF's text can differ from its picture, which is why the assistant looks at the pages it points out and goes by the picture.
- **Reading a text copy before it is uploaded.** On Casa 0.397.5 or later an assistant whose role grants `Read` can open a text copy at the path the plugin returned, with its own file tool; it can open that file only. Everywhere, it reads a text copy through Drive once it is uploaded, or a page at a time beside its image.
- **A chat attachment over 8 MB** cannot be passed on by chat. Put it in the archive's `_inbox/` folder on Drive yourself and ask the assistant to file it.
- **A document too large to download** is not filed unread. The assistant tells you and writes a card only if the archive clearly expects the paper.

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
