TOOLS = {"read_reference", "pdf_to_text", "page_image", "set_page_text", "check", "index_row",
         "archives", "register_archive", "set_access", "change_keeper"}


def test_vendored_stack_imports():
    import pymupdf, yaml, archive_server
    assert pymupdf.VersionBind == "1.28.2"
    assert archive_server.mcp.name == "archive"


def test_exactly_ten_tools_are_served():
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


def test_the_register_tools_keep_the_designs_argument_order():
    import asyncio, archive_server
    props = {t.name: list(t.input_schema["properties"]) for t in asyncio.run(archive_server.mcp.list_tools())}
    req = {t.name: set(t.input_schema.get("required", [])) for t in asyncio.run(archive_server.mcp.list_tools())}
    assert props["change_keeper"] == ["keeper_role", "keeper_name", "archive", "state"] == sorted(req["change_keeper"], key=props["change_keeper"].index)
    assert props["register_archive"] == ["name", "storage", "root_id", "place", "prefix", "holds", "keeper_role", "keeper_name", "as_role", "status", "state"]
    assert req["register_archive"] == {"storage", "root_id", "as_role", "state"}
    assert props["set_access"] == ["role", "name", "give", "take", "as_role", "state"] and req["set_access"] == {"role", "name", "as_role", "state"}
    assert props["archives"] == ["as_role"]


STANDING_LINE = ("Use before you answer anything from the operator's own or a company's papers (a contract, "
                 "a deed, a tax paper, a policy, a certificate), or are handed such a paper: the documents are "
                 "kept in archives, and the tool `archives` lists the ones kept here, where each is and which "
                 "agent keeps it.")


def test_the_archives_tool_description_starts_with_the_standing_line():
    import asyncio, archive_server
    d = {t.name: t.description for t in asyncio.run(archive_server.mcp.list_tools())}
    assert " ".join(d["archives"].split()).startswith(STANDING_LINE)
