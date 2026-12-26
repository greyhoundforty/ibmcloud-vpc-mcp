"""Write operations (disabled unless VPC_MCP_ALLOW_WRITE is set).

Every tool previews the change and makes none unless `confirm` is true; `dry_run`
forces a preview even when `confirm` is true.
"""

from typing import Any, Awaitable, Callable, Dict

from mcp.types import Tool, ToolAnnotations

from .registry import ToolContext, register


def _annotations(destructive: bool, idempotent: bool) -> ToolAnnotations:
    return ToolAnnotations(
        read_only_hint=False, destructive_hint=destructive, idempotent_hint=idempotent, open_world_hint=True)


def _instance_schema(**extra_properties: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "instance_id": {"type": "string", "description": "Instance ID"},
            "region": {"type": "string", "description": "Region name"},
            **extra_properties,
            "confirm": {
                "type": "boolean",
                "description": "Must be true to make the change; otherwise only a preview is returned (default false)"
            },
            "dry_run": {
                "type": "boolean",
                "description": "If true, only preview the change even when confirm is true (default false)"
            },
        },
        "required": ["instance_id", "region"],
    }


async def _preview_or_run(ctx: ToolContext, arguments: Dict[str, Any], action: str,
                          execute: Callable[[], Awaitable[Any]]) -> Dict[str, Any]:
    instance = await ctx.vpc_manager.get_instance(arguments['instance_id'], arguments['region'])
    plan = {
        'action': action,
        'instance_id': arguments['instance_id'],
        'instance_name': instance.get('name'),
        'instance_status': instance.get('status'),
        'region': arguments['region'],
    }
    if arguments.get('dry_run') or not arguments.get('confirm'):
        return {**plan, 'executed': False,
                'message': 'No changes made. Call again with confirm=true to execute.'}
    result = await execute()
    return {**plan, 'executed': True, 'result': result}


@register(
    Tool(
        name="start_instance",
        description="Start a stopped instance. Changes resources: requires confirm=true, otherwise only previews.",
        input_schema=_instance_schema(),
        annotations=_annotations(destructive=False, idempotent=True),
    )
)
async def start_instance(ctx: ToolContext, arguments: Dict[str, Any]):
    return await _preview_or_run(ctx, arguments, 'start', lambda: ctx.vpc_manager.instance_action(
        arguments['instance_id'], arguments['region'], 'start'))


@register(
    Tool(
        name="stop_instance",
        description="Stop a running instance. Interrupts its workload: requires confirm=true, otherwise only previews.",
        input_schema=_instance_schema(force={
            "type": "boolean",
            "description": "Stop immediately without a graceful shutdown (default false)"
        }),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def stop_instance(ctx: ToolContext, arguments: Dict[str, Any]):
    return await _preview_or_run(ctx, arguments, 'stop', lambda: ctx.vpc_manager.instance_action(
        arguments['instance_id'], arguments['region'], 'stop', bool(arguments.get('force'))))


@register(
    Tool(
        name="reboot_instance",
        description="Reboot an instance. Interrupts its workload: requires confirm=true, otherwise only previews.",
        input_schema=_instance_schema(force={
            "type": "boolean",
            "description": "Reboot immediately without a graceful shutdown (default false)"
        }),
        annotations=_annotations(destructive=True, idempotent=False),
    )
)
async def reboot_instance(ctx: ToolContext, arguments: Dict[str, Any]):
    return await _preview_or_run(ctx, arguments, 'reboot', lambda: ctx.vpc_manager.instance_action(
        arguments['instance_id'], arguments['region'], 'reboot', bool(arguments.get('force'))))


@register(
    Tool(
        name="delete_instance",
        description="Permanently delete an instance. Irreversible: requires confirm=true, otherwise only previews.",
        input_schema=_instance_schema(),
        annotations=_annotations(destructive=True, idempotent=True),
    )
)
async def delete_instance(ctx: ToolContext, arguments: Dict[str, Any]):
    async def execute():
        await ctx.vpc_manager.delete_instance(arguments['instance_id'], arguments['region'])
        return {'deleted': True}
    return await _preview_or_run(ctx, arguments, 'delete', execute)
