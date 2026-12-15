"""The archive plugin's MCP server: the tools a Casa agent uses to keep a
document archive (page-marked text copies, page images, record checks)."""
import functools
import inspect

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

mcp = MCPServer("archive")


def _tool(fn):
    """Serve `fn` as an MCP tool and return it unchanged.

    mcp 2.x would run a sync tool on a worker thread; `fn` runs here directly
    on the event-loop thread, so one call finishes before the next starts.

    2.x also shows the agent only "Error executing tool <name>" for any
    exception that is not a ToolError. Every failure keeps its text, so each
    is raised as the SDK's ToolError, whose text reaches the agent.

    Output stays unstructured, the text-only result Casa reads.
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
    return fn


@_tool
def read_reference(name: str) -> str:
    """Return one of the archive skill's reference files, by name."""
    raise ToolError("not built yet")


@_tool
def pdf_to_text(handoff_path: str, record_id: str, source_path: str) -> str:
    """Turn a PDF in the handoff folder into a page-marked text copy, and list
    the pages worth looking at."""
    raise ToolError("not built yet")


@_tool
def page_image(pdf_path: str, page: int, text_path: str | None = None) -> list:
    """Return one page of a PDF as an image; when a text copy is given, that
    page's text comes with it."""
    raise ToolError("not built yet")


@_tool
def set_page_text(text_path: str, page: int | None = None, text: str | None = None,
                  state: str | None = None, record_id: str | None = None,
                  source_path: str | None = None) -> str:
    """Write your reading of one page into a text copy, or set the copy's final
    record id and source path."""
    raise ToolError("not built yet")


@_tool
def check(text: str, file_name: str | None = None) -> str:
    """Report mechanical problems in a record card or an INDEX.md. Never
    changes anything."""
    raise ToolError("not built yet")


@_tool
def index_row(card: str) -> str:
    """Render a record card's row for INDEX.md."""
    raise ToolError("not built yet")


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
