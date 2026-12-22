"""The archive plugin's MCP server: the tools a Casa agent uses to keep a
document archive (page-marked text copies, page images, record checks)."""
import contextlib
import datetime
import functools
import hashlib
import inspect
import json
from pathlib import Path, PurePosixPath

from pydantic import ConfigDict, StrictBool, ValidationError

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.utilities.func_metadata import FuncMetadata
from mcp.server.mcpserver.utilities.types import Image

import casa_handoff
import cards
import index
import pdf_text  # first PDF import: it mutes MuPDF's stdout diagnostics
import references
import register
import register_store
import textcopy

mcp = MCPServer("archive")


class _ArgumentError(ValidationError):
    """The SDK keeps a ValidationError's text during validation, but drops a ToolError's."""

    def __str__(self):
        problems = []
        for error in self.errors():
            name, *items = error["loc"]
            kind = error["type"]
            if kind == "missing":
                problem = f"{name} is missing"
            elif kind == "extra_forbidden":
                problem = f"{name!r} is unexpected"
            elif kind == "list_type" or items:
                problem = f"{name} must be a list of archive names"
            elif kind.startswith("int"):
                problem = f"{name} must be an integer"
            elif kind == "bool_type":
                problem = f"{name} must be true or false"
            else:
                problem = f"{name} must be text"
            if problem not in problems:
                problems.append(problem)
        return _sentence("Check the arguments: " + ", ".join(problems))


class _ToolMetadata(FuncMetadata):
    def validate_arguments(self, arguments_to_validate):
        try:
            return super().validate_arguments(arguments_to_validate)
        except ValidationError as exc:
            raise _ArgumentError.from_exception_data(exc.title, exc.errors()) from None


class _RegisterMetadata(_ToolMetadata):
    def pre_parse_json(self, data):
        # A quoted list must never grant access, and even "null" can be a place.
        return data


def _tool(fn):
    """Serve `fn` as an MCP tool and return it unchanged.

    mcp 2.x would run a sync tool on a worker thread; `fn` runs here directly
    on the event-loop thread, so one call finishes before the next starts.

    2.x also shows the agent only "Error executing tool <name>" for any
    exception that is not a ToolError. Every failure keeps its text, so each
    is raised as the SDK's ToolError, whose text reaches the agent.

    Output stays unstructured, the text-only result Casa reads. A call with an
    argument `fn` does not declare is refused, and the served schema says so
    (`_configure_arguments`).
    """
    @functools.wraps(fn)
    async def call(**kwargs):
        try:
            result = fn(**kwargs)
            if inspect.isawaitable(result):
                result = await result
            return result
        except Exception as exc:
            raise ToolError(str(exc) or type(exc).__name__) from exc

    mcp.tool(structured_output=False)(call)
    _configure_arguments(mcp._tool_manager.get_tool(fn.__name__))
    return fn


def _configure_arguments(tool) -> None:
    """Report validation failures plainly and forbid undeclared arguments.

    The SDK's argument model ignores such an argument: the call passes, the
    tool never sees it, and nothing says so, while Casa's tap card shows the
    call's arguments as they were sent. The SDK has no setting for this, and
    server/vendor is not edited: the tool's argument model is replaced by a
    subclass of itself with pydantic's `extra="forbid"` (the SDK reads
    `arg_model` on every call), and the schema is the subclass's, which
    carries `"additionalProperties": false`.
    """
    metadata = _ToolMetadata
    if tool.name in {"archives", "register_archive", "set_access", "change_keeper"}:
        metadata = _RegisterMetadata
    elif tool.name in {"read_reference", "pdf_to_text", "page_image", "set_page_text", "check", "index_row"}:
        # As for register tools, JSON-looking text (even "null") is literal.
        metadata = _RegisterMetadata
    tool.fn_metadata = metadata(**dict(tool.fn_metadata))
    model = tool.fn_metadata.arg_model
    strict = type(model.__name__, (model,), {"model_config": ConfigDict(extra="forbid")})
    tool.fn_metadata.arg_model = strict
    tool.parameters = strict.model_json_schema(by_alias=True)


PRODUCER = "archive"
_PLUGIN_ROOT = Path(__file__).resolve().parent.parent
_DAMAGED = "This PDF could not be read: it looks damaged."
_STATES_SENTENCE = ('state must be "scan" (you read the page from its image) or "unreadable" '
                    '(you could not read it); "text" is only for text taken from the PDF itself.')
_SHAPES_SENTENCE = ("Pass either page, text and state together to write one page, or "
                    "record_id and source_path together to give the text copy its final "
                    "record, and nothing else.")


# --- refusals as sentences -----------------------------------------------------

def _sentence(text) -> str:
    """One line, capitalised, ending in a full stop."""
    text = " ".join(str(text).split()) or "Something went wrong"
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "?", "!")) else text + "."


@contextlib.contextmanager
def _plainly():
    """Turn whatever goes wrong inside a tool into one plain sentence."""
    try:
        yield
    except ToolError as exc:
        raise ToolError(_sentence(str(exc))) from None
    except casa_handoff.HandoffError as exc:
        if exc.kind == "not_a_handoff_file":
            raise ToolError("There is no file in the handoff folder at that path; use the "
                            "handoff path another tool returned.") from None
        if exc.kind == "file_too_large":
            raise ToolError(f"This file is larger than the handoff folder's limit of "
                            f"{casa_handoff.MAX_FILE_BYTES:,} bytes.") from None
        raise ToolError(_sentence(exc)) from None
    except (textcopy.TextCopyError, cards.CardError, pdf_text.PdfError, register_store.RegisterError) as exc:
        raise ToolError(_sentence(exc.message)) from None
    except Exception as exc:
        raise ToolError(_sentence(str(exc) or "Something went wrong")) from None


def _pdf(fn, *args):
    """Call a pdf_text function; a PDF that breaks it gets one sentence."""
    try:
        return fn(*args)
    except pdf_text.PdfError as exc:
        raise ToolError(_sentence(exc.message)) from None
    except Exception:
        raise ToolError(_DAMAGED) from None


# --- the handoff folder ----------------------------------------------------------

def _take(path: str) -> bytes:
    return casa_handoff.capture(path)[1]


def _put(filename: str, text: str) -> str:
    return casa_handoff.publish(PRODUCER, filename, data=text.encode("utf-8"))["path"]


def _copy_name(source_path: str) -> str:
    """`<source file's base name without extension>.text.md`."""
    stem = PurePosixPath(PurePosixPath(source_path).name).stem
    return f"{stem or 'document'}.text.md"


def _read_copy(path: str) -> tuple[str, textcopy.TextCopy]:
    name, data = casa_handoff.capture(path)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ToolError("This file is not a text copy: it is not UTF-8 text.") from None
    try:
        return name, textcopy.parse(text)
    except textcopy.TextCopyError as exc:
        raise ToolError(_sentence(f"This file is not a text copy made by pdf_to_text: {exc.message}")) from None


def _require_page(tc: textcopy.TextCopy, page) -> textcopy.Page:
    for p in tc.pages:
        if p.number == page:
            return p
    count = len(tc.pages)
    raise ToolError(f"This text copy has {count} page{'' if count == 1 else 's'}; there is no page {page}.")


def _plugin_version() -> str:
    manifest = json.loads((_PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    return manifest["version"]


def _reply(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False)


# --- the tools ---------------------------------------------------------------------

@_tool
def read_reference(name: str, as_file: StrictBool = False) -> str:
    """Read one of the archive skill's reference files, by name. Use it when the
    skill tells you to open a reference: the full baseline rules (their text is
    dated), how to define a new archive, the GUIDE.md and README.md templates,
    the baseline changelog (what each revision of the text changed, and what to
    do in an archive filed under an earlier text), how to convert a legacy
    archive, how to correct records and add signed copies, or the register
    of archives (who keeps which archive, and what to do when a register tool
    refuses).

    Arguments:
    - name: one of "baseline-v1", "corrections", "define-archive", "guide-template",
      "readme-template", "changelog", "migrate-legacy", "register" (no ".md",
      no folder).
    - as_file: true for the copy of "baseline-v1" in _archive/; never type that
      copy. You get JSON with the file's handoff_path and sha256.

    By default returns the file's text as it is. Any other name is refused
    with a sentence listing the valid ones. It reads only this plugin's own
    reference files.
    """
    with _plainly():
        try:
            if not as_file:
                return references.read(name)
            if name in references.NAMES and name != "baseline-v1":
                raise ToolError(f"Only baseline-v1 is handed over as a file; read {name} without as_file.")
            data = references.read_bytes(name)
        except KeyError as exc:
            raise ToolError(exc.args[0]) from None
        except OSError:
            raise ToolError(f"The reference {name} is missing from this plugin's install.") from None
        try:
            path = casa_handoff.publish(PRODUCER, "baseline-v1.md", data=data)["path"]
        except casa_handoff.HandoffError as exc:
            if exc.kind == "handoff_unavailable":
                raise ToolError("There is no handoff folder here, so the baseline cannot be handed over "
                                "as a file. Do not type the copy: tell the operator that it is still owed.") from None
            raise
        return _reply({"handoff_path": path, "sha256": hashlib.sha256(data).hexdigest()})


@_tool
def pdf_to_text(handoff_path: str, record_id: str, source_path: str) -> str:
    """Make a page-marked text copy of a PDF, and list the pages worth looking at.
    Use it first when filing or reading a PDF: it gives you the document's text
    page by page, so you can read it and later cite pages as [p.N].

    Arguments:
    - handoff_path: the PDF's path in the handoff folder, as another tool returned
      it (for example the path the Drive plugin's download returned).
    - record_id: the id of the record the text copy belongs to. When the record
      has no id yet, pass a placeholder and set the final one later with
      set_page_text.
    - source_path: where the original PDF sits in the archive (for example
      "_inbox/scan.pdf"); it is written into the text copy's header, and the text
      copy is named after its file name: "scan.pdf" gives "scan.text.md".

    Returns JSON:
    - text_path: the handoff path of the new text copy (upload this file with the
      Drive plugin; pass it to page_image and set_page_text).
    - pages: how many pages the PDF has.
    - sha256 and bytes: the PDF's SHA-256 hash and its size in bytes.
    - text_status: "text-layer" (every page has text from the PDF itself), "scan"
      (some page is marked as read from its image) or "partial" (some page is
      marked unreadable: not read yet). This tool never marks a page "scan":
      only set_page_text does, once you have read the page from its image.
    - look_at: page numbers worth looking at with page_image: every page in why.
    - why: why each of those pages is listed, as a list of {"reason", "pages"};
      a page is under every reason that applies, and a reason with no page is
      left out. The reasons, in this order:
      "not read yet: read it from the image": the page is marked unreadable. It
      has no text; or some of its text is hidden (drawn invisibly, with or
      without a picture on the page) or at least half of it lies under a
      picture drawn after it, either of which is how a scanner stores its own
      reading, so none of the page's text is kept; or it is mostly a picture
      with a few words of its own, which are kept and are not the whole page.
      "an image is drawn over part of the text: go by the image": a signature,
      a stamp or a pasted picture lies over part of the text, which may hold
      words the page does not show.
      "the text reads oddly": words run together, or characters stand for
      glyphs the PDF does not name. The text is kept as it is.
      "an image over part of the page may hold words the text lacks".
      "form fields: a choice may show only on the page": not every choice
      reaches the text.
      "a mark or note was added to the page": a pen mark is not in the text.
      "stored rotated: a table may read out of order".
      "the PDF library could not read it cleanly".
      "text is used as a stencil: check which words show": words that cut the
      shape for what is painted next may not show themselves, or may come twice
      in the text.
    - small_images: pages not on look_at that carry a small image: a logo, a
      signature, a stamp, a pasted clipping. Look at enough of them to know what
      the images are: a letterhead on every page needs one look; a signature, a
      stamp or a clipping needs its page looked at, and a clipping with words
      makes the page one to write out.

    Both lists are hints. A hint, not a complete list: a page on neither can
    still show something its text lacks, such as a mark drawn into the page
    itself, so also look at a page whose text reads oddly to you. The image is
    the authority, also on a page with text.

    It does not read pages for you: it has no OCR. Look at each page in look_at
    with page_image; where it is not read yet, or the image shows words the text
    lacks or lacks words the text has, write the page as the image shows it
    with set_page_text, state "scan". Two pages stay "unreadable" instead: one
    whose image you cannot read, and one the archive's GUIDE or the operator
    says is not to be copied (set_page_text says what its text then is). It
    never changes the PDF.
    """
    with _plainly():
        pdf = _take(handoff_path)
        made = datetime.date.today().isoformat()
        converted = _pdf(pdf_text.convert, pdf, record_id, source_path, made, _plugin_version())
        path = _put(_copy_name(source_path), textcopy.render(converted.text_copy))
        return _reply({
            "text_path": path,
            "pages": len(converted.text_copy.pages),
            "sha256": converted.sha256,
            "bytes": converted.size,
            "text_status": converted.text_copy.header["text_status"],
            "look_at": converted.look_at,
            "why": converted.why,
            "small_images": converted.small_images,
        })


@_tool
def page_image(pdf_path: str, page: int, text_path: str | None = None, part: str | None = None) -> list:
    """Show one page of a PDF as an image, as a person would see it (stamps,
    handwriting and annotations included; a note added to the page shows as its
    icon, not always with its words). Use it to read a page that is not
    read yet, to check a page pdf_to_text listed in look_at or small_images, or
    to look at the page an answer rests on before relying on it.

    Arguments:
    - pdf_path: the PDF's path in the handoff folder, as another tool returned it
      (for example the path the Drive plugin's download returned).
    - page: the page number, counting from 1.
    - text_path: optional; the handoff path of that PDF's text copy (from
      pdf_to_text or set_page_text). Give it to compare the image with the text.
    - part: optional; "top" or "bottom" shows that half of the page (the two
      halves share a tenth of the page's height), usually at a higher resolution
      (a half is no finer where the whole page already reaches the width limit). Use it
      for small print, and to read a figure the second time. Leave it out for
      the whole page.

    Returns the page as an image, as large as you can take one in: the whole
    page at up to 200 dpi, a half at up to 300 dpi. It is a PNG, or a JPEG where
    a PNG would be too large. With text_path, also that page's marker line
    (such as "[p.3 | scan]") and the whole page's text exactly as they stand in
    the text copy. Any other part is refused.

    It does not read the image for you and never changes anything: to put your
    reading into the text copy, call set_page_text.
    """
    with _plainly():
        data, kind = _pdf(pdf_text.render_page, _take(pdf_path), page, part)
        out = [Image(data=data, format=kind)]
        if text_path is not None:
            _, tc = _read_copy(text_path)
            one = textcopy.TextCopy(tc.header, [_require_page(tc, page)])
            out.append(textcopy.render(one).split("\n```\n", 1)[1].strip("\n"))
        return out


@_tool
def set_page_text(text_path: str, page: int | None = None, text: str | None = None,
                  state: str | None = None, record_id: str | None = None,
                  source_path: str | None = None) -> str:
    """Change a text copy, in one of two ways. Each call writes a new text copy
    to the handoff folder and returns its path; the one you passed is left as it
    was, so always continue with the path this returns.

    1. Write one page as you read it from its image, or leave out a page that
       is not to be copied: pass page, text and state.
    2. Give the text copy its final record: pass record_id and source_path (after
       you have decided the record's id and filed the original).
    Any other combination is refused.

    Arguments:
    - text_path: the handoff path of the text copy, as pdf_to_text or an earlier
      set_page_text returned it.
    - page: the page number, counting from 1.
    - text: the page's words as you read them from page_image, the whole page;
      it replaces the page's text, also a text the PDF gave. May be empty for an
      unreadable page. For a page that the archive's GUIDE or the operator says
      is not to be copied (a passport copy inside a file): one line in square
      brackets saying what the page shows and why it was not copied.
    - state: "scan": you read this page from its image (never a machine's
      reading: not a scanner's text layer, not OCR, not Drive's reading of the
      PDF). "unreadable": you could not read the page from its image (text is
      then empty or incomplete), or the page is left out on purpose and text is
      its bracketed line.
    - record_id: the record's final id; written into the text copy's header.
    - source_path: the original's final path in the archive (for example
      "30-Tax/2025/2025-03-12_aanslag_th-7c21e4.pdf"); written into the header,
      and the new text copy is named after its file name
      ("2025-03-12_aanslag_th-7c21e4.text.md"). A page edit keeps the file name.

    Returns JSON:
    - text_path: the handoff path of the new text copy.
    - text_status: "text-layer", "scan" or "partial", as in pdf_to_text.
    - unreadable: the page numbers still marked unreadable.

    It does not check your reading, and it does not upload anything: upload the
    returned file with the Drive plugin.
    """
    with _plainly():
        editing = page is not None and text is not None and state is not None
        naming = record_id is not None and source_path is not None
        if not (editing and record_id is None and source_path is None) and \
                not (naming and page is None and text is None and state is None):
            raise ToolError(_SHAPES_SENTENCE)
        name, tc = _read_copy(text_path)
        if editing:
            if state not in ("scan", "unreadable"):
                raise ToolError(_sentence(_STATES_SENTENCE))
            _require_page(tc, page)
            tc = textcopy.set_page(tc, page, text, state)
        else:
            tc = textcopy.set_identity(tc, record_id, source_path)
            name = _copy_name(source_path)
        path = _put(name, textcopy.render(tc))
        return _reply({
            "text_path": path,
            "text_status": textcopy.text_status(tc.pages),
            "unreadable": [p.number for p in tc.pages if p.state == "unreadable"],
        })


def _kind(text: str) -> str:
    lines = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    first = next((line for line in lines if line.strip()), "")
    if first.strip() == "```yaml":
        return "card"
    if cards.unescape(first).startswith("# "):
        return "index"
    raise ToolError('This text is neither a record card, which opens with a ```yaml block, '
                    'nor an INDEX.md, which opens with a "# " title line.')


@_tool
def check(text: str, file_name: str | None = None) -> str:
    """Check a record card or an INDEX.md for mechanical problems before you
    write it, or after someone edited it. A text given with a card's file_name
    is checked as a card. Without file_name, a text that opens with a ```yaml
    block is checked as a card and one that opens with a "# " title line as an
    index.

    For a card: the header parses, values are quoted, no key is written twice
    and no YAML anchor or alias is used, required fields are present, each field
    has its shape (one value, or a list of values), every file entry has a role
    and a path that ends in the file's name, vocabulary values are valid, the id
    is well formed and matches the file name, and the card's size without its
    History (a warning). A held record needs exactly one original. Each original
    and partly-signed entry needs sha256, format and bytes. An unfinished change
    in History gives a warning. For an index: the header row with its separator line,
    row and size limits, broken cells, duplicate ids, a stale record count (a
    warning), and lines Markdown shows otherwise than they are read (warnings):
    a table line indented with a tab or four spaces, a second separator line
    directly under the first, and a row under the table without its opening |.
    Backslash escapes that Google Docs adds are read as the character they
    escape.

    Arguments:
    - text: the full text of the card or the INDEX.md.
    - file_name: a card's file name (for example
      "2026-06-30_share-purchase-agreement_th-91be07.md"), so the id and date in
      the name can be compared with the header. Give it for every card: the text
      is then checked as a card even when a person's edit damaged its first
      line. For an INDEX.md leave it out, or give "INDEX.md".

    Returns JSON:
    - kind: "card" or "index".
    - problems: a list of {"code", "message"}; each must be fixed.
    - warnings: a list of {"code", "message"}; worth a look, not an error.
    Both lists are empty when all is well.

    It reports mechanical problems only: it never judges whether a title, date,
    type or summary is right, and it never changes the text.
    """
    with _plainly():
        if file_name is None:
            kind = _kind(text)
        else:
            kind = "index" if cards.base_name(file_name) == "INDEX.md" else "card"
        findings = cards.check_card(text, file_name) if kind == "card" else index.check_index(text)
        return _reply({
            "kind": kind,
            "problems": [{"code": f.code, "message": f.message} for f in findings if f.level == "problem"],
            "warnings": [{"code": f.code, "message": f.message} for f in findings if f.level == "warning"],
        })


@_tool
def index_row(card: str) -> str:
    """Make a record card's row for its folder's INDEX.md. Use it every time you
    add or update a row, so the row always says exactly what the card says.

    Arguments:
    - card: the whole card text, the yaml header and the body under it, as it
      is or will be stored; not the header alone.

    Returns the row as one line of plain text, ready to put in the INDEX.md
    table. A card with problems has no row: the refusal names the problems; run
    check on the card to see them in full. It does not write the INDEX.md.
    """
    with _plainly():
        return index.index_row(card)


# --- the register ----------------------------------------------------------------

STANDING_LINE = ("Use before you answer anything from the operator's own or a company's papers (a contract, "
                 "a deed, a tax paper, a policy, a certificate), or are handed such a paper: the documents are "
                 "kept in archives, and the tool `archives` lists the ones kept here, where each is and which "
                 "agent keeps it.")


def _register_reply(fn, **arguments):
    with _plainly():
        try:
            return _reply(fn(**arguments))
        except register_store.RegisterError:
            raise
        except Exception:
            raise ToolError("The register call failed, so tell the operator and try again later.") from None


def archives(as_role: str) -> str:
    """Look again just before filing. Only the keeper may file.

    Arguments:
    - as_role: your own role as the platform names it, as in filed_by.

    Returns JSON with the register's state, archives, agents and next steps.
    Each archive says where it is, who keeps it and whether you are its keeper,
    a reader or neither. This call writes nothing. If the register cannot be
    read or the call is refused, file nothing and register nothing.
    """
    return _register_reply(register.archives, as_role=as_role)


archives.__doc__ = STANDING_LINE + "\n\n" + inspect.getdoc(archives)
_tool(archives)


@_tool
def register_archive(*, name: str | None = None, storage: str, root_id: str, place: str | None = None,
                     prefix: str | None = None, holds: str | None = None, keeper_role: str | None = None,
                     keeper_name: str | None = None, as_role: str, status: str | None = None, state: str) -> str:
    """Add an archive on the operator's word, or update its place, contents or
    status. This tool never changes a recorded keeper. Use change_keeper for that.

    Arguments:
    - name: the first line of the GUIDE, fixed when added.
    - storage: "drive".
    - root_id: the archive folder's id, which identifies it in that storage.
    - place: where to find the folder.
    - prefix: the record id prefix in the GUIDE, fixed when added.
    - holds: what papers the archive holds.
    - keeper_role and keeper_name: the role and name the operator chose.
    - as_role: your own role.
    - status: "active" (the default for a new archive) or "retired".
    - state: the last state you saw, as text.

    Give all fields except status for a new archive. For an update leave out
    fields that stay as they are. Returns JSON with the entry, what changed
    and the next state. On "0" it only starts the register, so call again with
    the returned state. A refusal leaves the entry alone and says what to do.
    """
    return _register_reply(register.register_archive, name=name, storage=storage, root_id=root_id,
                           place=place, prefix=prefix, holds=holds, keeper_role=keeper_role,
                           keeper_name=keeper_name, as_role=as_role, status=status, state=state)


@_tool
def set_access(*, role: str, name: str, give: list[str] | None = None,
               take: list[str] | None = None, as_role: str, state: str) -> str:
    """Record the operator's answer about which archives an agent may use.

    Arguments:
    - role and name: the agent's platform role and display name.
    - give: a list of archive names to add, or ["all"] for all archives.
    - take: a list of archive names to remove.
    - as_role: your own role.
    - state: the last state you saw, as text.

    Omit both lists to record the answer without changing access. Returns JSON
    with the agent and the next state. On "0" it only starts the register.
    A refusal leaves access alone. To take away an archive the agent keeps,
    change its keeper first.
    """
    return _register_reply(register.set_access, role=role, name=name, give=give, take=take,
                           as_role=as_role, state=state)


@_tool
def change_keeper(keeper_role: str, keeper_name: str, archive: str, state: str) -> str:
    """Hand archives to a new keeper, only on the operator's word. On Casa this
    works only in a chat with the operator: the first call posts an approval
    card and tells you to wait; once approved, make the same call again with
    exactly the same arguments. Elsewhere there is no card and the call takes
    effect at once, so call it only after the operator has said yes to this change.

    Arguments:
    - keeper_role: the new keeper's platform role.
    - keeper_name: the new keeper's display name.
    - archive: one registered name, or "all" for every active archive.
    - state: the state from archives when you looked up the names, as text.

    Returns JSON with the archives changed, the new keeper's first steps and
    the next state. On "0" it only starts the register. A refusal changes no
    keeper. Look again with archives before asking again.
    """
    return _register_reply(register.change_keeper, keeper_role=keeper_role, keeper_name=keeper_name,
                           archive=archive, state=state)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
