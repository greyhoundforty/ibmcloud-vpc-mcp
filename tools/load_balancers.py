"""Load balancers, listeners, listener policies and rules, pools, pool members and profiles."""

from typing import Any, Dict

from mcp.types import Tool

from .registry import ToolContext, register


@register(
    Tool(
        name="list_load_balancers",
        description="List load balancers in a region",
        input_schema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "description": "Region name"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results per page (optional; omit to return all results)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token from a previous next_start (optional)"
                }
            },
            "required": [
                "region"
            ]
        }
    )
)
async def list_load_balancers(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancers(
        arguments['region'],
        arguments.get('limit'),
        arguments.get('start')
    )


@register(
    Tool(
        name="get_load_balancer",
        description="Get detailed information about a load balancer",
        input_schema={
            "type": "object",
            "properties": {
                "load_balancer_id": {
                    "type": "string",
                    "description": "Load balancer ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "load_balancer_id",
                "region"
            ]
        }
    )
)
async def get_load_balancer(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_load_balancer(arguments['load_balancer_id'], arguments['region'])


@register(
    Tool(
        name="list_load_balancer_listeners",
        description="List listeners of a load balancer",
        input_schema={
            "type": "object",
            "properties": {
                "load_balancer_id": {
                    "type": "string",
                    "description": "Load balancer ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "load_balancer_id",
                "region"
            ]
        }
    )
)
async def list_load_balancer_listeners(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancer_listeners(arguments['load_balancer_id'], arguments['region'])


@register(
    Tool(
        name="list_load_balancer_pools",
        description="List backend pools of a load balancer",
        input_schema={
            "type": "object",
            "properties": {
                "load_balancer_id": {
                    "type": "string",
                    "description": "Load balancer ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "load_balancer_id",
                "region"
            ]
        }
    )
)
async def list_load_balancer_pools(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancer_pools(arguments['load_balancer_id'], arguments['region'])


@register(
    Tool(
        name="list_load_balancer_pool_members",
        description="List members of a load balancer pool",
        input_schema={
            "type": "object",
            "properties": {
                "load_balancer_id": {
                    "type": "string",
                    "description": "Load balancer ID"
                },
                "pool_id": {
                    "type": "string",
                    "description": "Pool ID"
                },
                "region": {
                    "type": "string",
                    "description": "Region name"
                }
            },
            "required": [
                "load_balancer_id",
                "pool_id",
                "region"
            ]
        }
    )
)
async def list_load_balancer_pool_members(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancer_pool_members(
        arguments['load_balancer_id'],
        arguments['pool_id'],
        arguments['region']
    )


_LB_ID = {"load_balancer_id": {"type": "string", "description": "Load balancer ID"}}
_LISTENER_ID = {"listener_id": {"type": "string", "description": "Listener ID"}}
_POLICY_ID = {"policy_id": {"type": "string", "description": "Listener policy ID"}}
_REGION = {"region": {"type": "string", "description": "Region name"}}


def _schema(properties: Dict[str, Any], required: list) -> Dict[str, Any]:
    return {"type": "object", "properties": {**properties, **_REGION}, "required": [*required, "region"]}


@register(
    Tool(
        name="list_load_balancer_listener_policies",
        description="List the policies of a load balancer listener (L7 routing rules such as redirect, forward or reject)",
        input_schema=_schema({**_LB_ID, **_LISTENER_ID}, ["load_balancer_id", "listener_id"]),
    )
)
async def list_load_balancer_listener_policies(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancer_listener_policies(
        arguments['load_balancer_id'], arguments['listener_id'], arguments['region'])


@register(
    Tool(
        name="get_load_balancer_listener_policy",
        description="Get one policy of a load balancer listener",
        input_schema=_schema(
            {**_LB_ID, **_LISTENER_ID, **_POLICY_ID}, ["load_balancer_id", "listener_id", "policy_id"]),
    )
)
async def get_load_balancer_listener_policy(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_load_balancer_listener_policy(
        arguments['load_balancer_id'], arguments['listener_id'], arguments['policy_id'], arguments['region'])


@register(
    Tool(
        name="list_load_balancer_listener_policy_rules",
        description="List the rules of a load balancer listener policy (the conditions the policy matches on)",
        input_schema=_schema(
            {**_LB_ID, **_LISTENER_ID, **_POLICY_ID}, ["load_balancer_id", "listener_id", "policy_id"]),
    )
)
async def list_load_balancer_listener_policy_rules(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancer_listener_policy_rules(
        arguments['load_balancer_id'], arguments['listener_id'], arguments['policy_id'], arguments['region'])


@register(
    Tool(
        name="get_load_balancer_listener_policy_rule",
        description="Get one rule of a load balancer listener policy",
        input_schema=_schema(
            {**_LB_ID, **_LISTENER_ID, **_POLICY_ID, "rule_id": {"type": "string", "description": "Rule ID"}},
            ["load_balancer_id", "listener_id", "policy_id", "rule_id"]),
    )
)
async def get_load_balancer_listener_policy_rule(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_load_balancer_listener_policy_rule(
        arguments['load_balancer_id'], arguments['listener_id'], arguments['policy_id'],
        arguments['rule_id'], arguments['region'])


@register(
    Tool(
        name="list_load_balancer_profiles",
        description="List the load balancer profiles available in a region (the sizing and feature tiers)",
        input_schema={
            "type": "object",
            "properties": {
                **_REGION,
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results per page (optional; omit to return all results)"
                },
                "start": {
                    "type": "string",
                    "description": "Pagination start token from a previous next_start (optional)"
                }
            },
            "required": ["region"]
        },
    )
)
async def list_load_balancer_profiles(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.list_load_balancer_profiles(
        arguments['region'], arguments.get('limit'), arguments.get('start'))


@register(
    Tool(
        name="get_load_balancer_profile",
        description="Get one load balancer profile by name",
        input_schema=_schema({"name": {"type": "string", "description": "Profile name, e.g. network-fixed"}}, ["name"]),
    )
)
async def get_load_balancer_profile(ctx: ToolContext, arguments: Dict[str, Any]):
    return await ctx.vpc_manager.get_load_balancer_profile(arguments['name'], arguments['region'])
