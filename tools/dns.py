"""IBM Cloud DNS Services zones and records."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_dns_instances",
        description=(
            "List the DNS Services instances of the account. The returned guid is the instance_id "
            "the other DNS tools need."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Only return instances with this name (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results per page (optional; omit to return all results)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token from a previous next_start (optional)"
                }
            }
        }
    )
)
async def list_dns_instances(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_dns_instances(
        arguments.get('name'), arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="list_dns_zones",
        description="List DNS zones in an IBM Cloud DNS Services instance (global service, not region-scoped)",
        input_schema={
            "type": "object",
            "properties": {
                "instance_id": {
                    "type": "string",
                    "description": "DNS Services instance ID (GUID); find it with list_dns_instances"
                },
                "vpc_id": {
                    "type": "string",
                    "description": "Only zones with a permitted network for this VPC ID (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results per page (optional; omit to return all results)"
                },
                "offset": {
                    "type": "integer",
                    "description": "Number of results to skip, from a previous next_offset (optional)"
                }
            },
            "required": [
                "instance_id"
            ]
        }
    )
)
async def list_dns_zones(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_dns_zones(
        arguments['instance_id'],
        arguments.get('vpc_id'),
        arguments.get('limit'),
        arguments.get('offset')
    )


@register(
    Tool(
        name="get_dns_zone",
        description="Get details of a DNS zone",
        input_schema={
            "type": "object",
            "properties": {
                "instance_id": {
                    "type": "string",
                    "description": "DNS Services instance ID (GUID); find it with list_dns_instances"
                },
                "zone_id": {
                    "type": "string",
                    "description": "DNS zone ID"
                }
            },
            "required": [
                "instance_id",
                "zone_id"
            ]
        }
    )
)
async def get_dns_zone(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_dns_zone(arguments['instance_id'], arguments['zone_id'])


@register(
    Tool(
        name="list_dns_records",
        description="List resource records in a DNS zone",
        input_schema={
            "type": "object",
            "properties": {
                "instance_id": {
                    "type": "string",
                    "description": "DNS Services instance ID (GUID); find it with list_dns_instances"
                },
                "zone_id": {
                    "type": "string",
                    "description": "DNS zone ID"
                },
                "type": {
                    "type": "string",
                    "description": "Filter by record type, e.g. A, CNAME (optional)"
                },
                "name": {
                    "type": "string",
                    "description": "Filter by record name (optional)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results per page (optional; omit to return all results)"
                },
                "offset": {
                    "type": "integer",
                    "description": "Number of results to skip, from a previous next_offset (optional)"
                }
            },
            "required": [
                "instance_id",
                "zone_id"
            ]
        }
    )
)
async def list_dns_records(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_dns_records(
        arguments['instance_id'],
        arguments['zone_id'],
        arguments.get('type'),
        arguments.get('name'),
        arguments.get('limit'),
        arguments.get('offset')
    )
