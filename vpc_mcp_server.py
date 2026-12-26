"""
IBM Cloud VPC MCP Server
Provides VPC resource management capabilities through MCP protocol
"""

import os
import json
import logging
from typing import Dict, List, Any
import asyncio

from mcp.server import Server
from mcp.types import (
    Resource,
    TextContent,
    TextResourceContents,
    Tool,
)
import mcp.server.stdio

from ibm_cloud_sdk_core.authenticators import IAMAuthenticator
from utils import VPCManager
from storage import StorageManager
from vpc_ui import REGIONAL_GRAPH_URI, create_regional_graph_resource
import tools
from tools import RawContent, ToolContext
from tools.errors import ToolExecutionError, format_error


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VPCMCPServer:
    def __init__(self):
        self.server = Server("ibm-vpc-mcp")
        self.ctx = ToolContext()
        self._setup_handlers()

    def _ensure_managers(self):
        """Create the VPC and storage managers on first use."""
        if not self.ctx.vpc_manager:
            api_key = os.environ.get('IBMCLOUD_API_KEY')
            if not api_key:
                raise ValueError("IBMCLOUD_API_KEY environment variable not set")
            authenticator = IAMAuthenticator(apikey=api_key)
            self.ctx.vpc_manager = VPCManager(authenticator)
            self.ctx.storage_manager = StorageManager(None, authenticator)

    def _setup_handlers(self):
        """Set up MCP server handlers"""
        @self.server.list_tools()
        async def list_tools() -> List[Tool]:
            return tools.list_tools()

        @self.server.list_resources()
        async def list_resources() -> List[Resource]:
            return [
                Resource(
                    uri=REGIONAL_GRAPH_URI,
                    name="IBM Cloud VPC Regional Graph",
                    description=(
                        "Interactive SVG world-map showing IBM Cloud regions "
                        "with VPC counts. Call show_regional_vpc_graph to "
                        "populate with live data."
                    ),
                    mimeType="text/html",
                )
            ]

        @self.server.read_resource()
        async def read_resource(uri: str) -> List[TextResourceContents]:
            if str(uri) == REGIONAL_GRAPH_URI:
                self._ensure_managers()
                regions_data = await self.ctx.vpc_manager.get_regional_vpc_counts()
                ui_resource = create_regional_graph_resource(regions_data)
                return [
                    TextResourceContents(
                        uri=REGIONAL_GRAPH_URI,
                        mimeType="text/html",
                        text=ui_resource.resource.text,
                    )
                ]
            raise ValueError(f"Unknown resource URI: {uri}")

        @self.server.call_tool()
        async def call_tool(name: str, arguments: Dict[str, Any]) -> List[TextContent]:
            try:
                self._ensure_managers()
                result = await tools.call_tool(self.ctx, name, arguments)
                if isinstance(result, RawContent):
                    return result.content
                return [TextContent(
                    type="text",
                    text=json.dumps(result, indent=2)
                )]

            except Exception as e:
                logger.error(f"Error executing tool {name}: {str(e)}")
                # The MCP SDK turns a raised exception into an isError result carrying this text
                raise ToolExecutionError(format_error(e)) from e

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
