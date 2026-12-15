TOOLS = {"read_reference", "pdf_to_text", "page_image", "set_page_text", "check", "index_row"}


def test_vendored_stack_imports():
    import pymupdf, yaml, archive_server
    assert pymupdf.VersionBind == "1.28.2"
    assert archive_server.mcp.name == "archive"


def test_exactly_six_tools_are_served():
    import asyncio, archive_server
    names = {t.name for t in asyncio.run(archive_server.mcp.list_tools())}
    assert names == TOOLS
