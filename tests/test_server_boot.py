TOOLS = {"read_reference", "pdf_to_text", "page_image", "set_page_text", "check", "index_row"}


def test_vendored_stack_imports():
    import pymupdf, yaml, archive_server
    assert pymupdf.VersionBind == "1.28.2"
    assert archive_server.mcp.name == "archive"


def test_exactly_six_tools_are_served():
    import asyncio, archive_server
    names = {t.name for t in asyncio.run(archive_server.mcp.list_tools())}
    assert names == TOOLS


def test_an_undeclared_argument_is_refused():
    import asyncio, archive_server, pytest
    schema = {t.name: t.input_schema for t in asyncio.run(archive_server.mcp.list_tools())}
    assert all(s.get("additionalProperties") is False for s in schema.values())
    with pytest.raises(Exception) as refused:
        asyncio.run(archive_server.mcp.call_tool(
            "set_page_text", {"text_path": "t.txt", "page_text": "x"}))
    assert "page_text" in str(refused.value)
    assert "not built yet" not in str(refused.value)
