"""
IBM Cloud VPC MCP Server
Provides VPC resource management capabilities through MCP protocol
"""

import os
import json
import logging
from typing import Optional
import asyncio

from mcp import MCPError
from mcp.server import Server, ServerRequestContext
from mcp.types import (
    INVALID_PARAMS,
    CallToolRequestParams,
    CallToolResult,
    InputRequiredResult,
    ListResourcesResult,
    ListToolsResult,
    PaginatedRequestParams,
    ReadResourceRequestParams,
    ReadResourceResult,
    Resource,
    TextContent,
    TextResourceContents,
)
import mcp.server.stdio

from ibm_cloud_sdk_core.authenticators import IAMAuthenticator
from utils import VPCManager
from storage import StorageManager
from vpc_ui import REGIONAL_GRAPH_URI, create_regional_graph_resource
import tools
from tools import RawContent, ToolContext
from tools import prompts, redact
from tools.errors import format_error


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VPCMCPServer:
    def __init__(self):
        self.server = Server(
            "ibm-vpc-mcp",
            on_list_tools=self._list_tools,
            on_call_tool=self._call_tool,
            on_list_resources=self._list_resources,
            on_read_resource=self._read_resource,
        )
        self.ctx = ToolContext()

    def _ensure_managers(self):
        """Create the VPC and storage managers on first use."""
        if not self.ctx.vpc_manager:
            api_key = os.environ.get('IBMCLOUD_API_KEY')
            if not api_key:
                raise ValueError("IBMCLOUD_API_KEY environment variable not set")
            authenticator = IAMAuthenticator(apikey=api_key)
            self.ctx.vpc_manager = VPCManager(authenticator)
            self.ctx.storage_manager = StorageManager(None, authenticator)

    async def _list_tools(
        self, ctx: ServerRequestContext, params: Optional[PaginatedRequestParams]
    ) -> ListToolsResult:
        return ListToolsResult(tools=tools.list_tools())

    async def _list_resources(
        self, ctx: ServerRequestContext, params: Optional[PaginatedRequestParams]
    ) -> ListResourcesResult:
        return ListResourcesResult(resources=[
            Resource(
                uri=REGIONAL_GRAPH_URI,
                name="IBM Cloud VPC Regional Graph",
                description=(
                    "Interactive SVG world-map showing IBM Cloud regions "
                    "with VPC counts. Call show_regional_vpc_graph to "
                    "populate with live data."
                ),
                mime_type="text/html",
            )
        ])

    async def _read_resource(
        self, ctx: ServerRequestContext, params: ReadResourceRequestParams
    ) -> ReadResourceResult:
        if str(params.uri) != REGIONAL_GRAPH_URI:
            raise MCPError(INVALID_PARAMS, f"Unknown resource URI: {params.uri}")
        self._ensure_managers()
        regions_data = await self.ctx.vpc_manager.get_regional_vpc_counts()
        ui_resource = create_regional_graph_resource(regions_data)
        return ReadResourceResult(contents=[
            TextResourceContents(
                uri=REGIONAL_GRAPH_URI,
                mime_type="text/html",
                text=ui_resource.resource.text,
            )
        ])

    async def _call_tool(
        self, ctx: ServerRequestContext, params: CallToolRequestParams
    ) -> CallToolResult | InputRequiredResult:
        try:
            # The MCP SDK no longer validates arguments against the tool's input schema
            tools.validate_arguments(params.name, params.arguments)
            self._ensure_managers()
            with prompts.request(ctx, params):
                result = await tools.call_tool(self.ctx, params.name, params.arguments)
        except prompts.InputNeeded as pending:
            return pending.result
        except Exception as e:
            logger.error(f"Error executing tool {params.name}: {redact.scrub(str(e), params.arguments)}")
            return CallToolResult(
                content=[TextContent(type="text", text=format_error(e, params.arguments))],
                is_error=True)

        if isinstance(result, RawContent):
            return CallToolResult(content=result.content)
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(result, indent=2))],
            structured_content=result)

    async def run(self):
        """Run the MCP server"""
        async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                self.server.create_initialization_options()
            )


async def main():
    server = VPCMCPServer()
    await server.run()


if __name__ == "__main__":
    asyncio.run(main())
