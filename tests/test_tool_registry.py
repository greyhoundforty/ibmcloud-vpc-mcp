"""
Registry-wide checks: every registered tool has a sound schema and dispatches to its handler
"""

import pytest
from unittest.mock import AsyncMock

import tools
from tools import ToolContext, RawContent

ALL_TOOLS = tools.list_tools()


def test_tool_names_are_unique():
    names = [t.name for t in ALL_TOOLS]
    assert len(names) == len(set(names))


@pytest.mark.parametrize('tool', ALL_TOOLS, ids=lambda t: t.name)
def test_schema_is_well_formed(tool):
    schema = tool.input_schema
    assert schema['type'] == 'object'
    assert tool.description
    assert set(schema.get('required', [])) <= set(schema['properties'])


@pytest.mark.parametrize('tool', ALL_TOOLS, ids=lambda t: t.name)
async def test_dispatches_with_only_required_arguments(tool):
    ctx = ToolContext(vpc_manager=AsyncMock(), storage_manager=AsyncMock())
    arguments = {name: 'x' for name in tool.input_schema.get('required', [])}

    result = await tools.call_tool(ctx, tool.name, arguments)

    assert result is not None


async def test_graph_tool_returns_raw_content():
    ctx = ToolContext(vpc_manager=AsyncMock())
    ctx.vpc_manager.get_regional_vpc_counts.return_value = [
        {'region_id': 'us-south', 'vpc_count': 1, 'vpc_names': ['vpc-a']}]

    result = await tools.call_tool(ctx, 'show_regional_vpc_graph', {})

    assert isinstance(result, RawContent)
    assert result.content[0].resource.mime_type == 'text/html'


async def test_unknown_tool_raises():
    with pytest.raises(ValueError, match='Unknown tool'):
        await tools.call_tool(ToolContext(), 'no_such_tool', {})


@pytest.mark.parametrize('tool', ALL_TOOLS, ids=lambda t: t.name)
def test_tools_are_annotated_read_only(tool):
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.destructive_hint is False
    assert tool.annotations.idempotent_hint is True


@pytest.mark.parametrize('tool', ALL_TOOLS, ids=lambda t: t.name)
def test_output_schema_matches_handler_return_type(tool):
    # Only the graph tool returns raw content blocks instead of a JSON object
    if tool.name == 'show_regional_vpc_graph':
        assert tool.output_schema is None
    else:
        assert tool.output_schema == {'type': 'object'}
