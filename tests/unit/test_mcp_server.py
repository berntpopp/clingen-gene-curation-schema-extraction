"""Smoke test that the MCP server registers its tools."""

from __future__ import annotations

import pytest

EXPECTED_TOOLS = {
    "get_kb_info",
    "search_sop",
    "get_classifications",
    "get_scoring_rule",
    "get_definitions",
    "get_sop_text_for_rule",
    "search_example_curations",
    "get_curation",
}


@pytest.mark.asyncio
async def test_mcp_tools_registered() -> None:
    from clingen_sop_extract.mcp.server import mcp

    tools = await mcp.list_tools()
    names = {t.name for t in tools}
    assert names >= EXPECTED_TOOLS
