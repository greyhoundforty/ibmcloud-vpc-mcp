#!/usr/bin/env python3
"""Check whether an MCP client shows the destructive-action prompt, without touching IBM Cloud.

Register it as a stdio server in the client under test (command: the venv's python, argument: this
file), then ask the client to "delete IKE policy probe in us-south, confirm true". The backend is
fake. Leave VPC_MCP_UNPROMPTED_DESTRUCTIVE unset to test the prompt; set it to allow to test the
override. Each call appends the client, protocol, prompt support and outcome to ~/vpc-mcp-probe.log.
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["VPC_MCP_ALLOW_WRITE"] = "true"

from mcp.types import CallToolResult  # noqa: E402

from vpc_mcp_server import VPCMCPServer  # noqa: E402

LOG = Path.home() / "vpc-mcp-probe.log"


class FakeBackend:
    async def list_ike_policies(self, region, limit=None, start=None):
        return {'ike_policies': [await self.get_ike_policy('probe', region)], 'count': 1, 'region': region}

    async def get_ike_policy(self, policy_id, region):
        return {"id": policy_id, "name": "probe-policy (fake)"}

    async def delete_vpn_policy(self, kind, policy_id, region):
        return None


class ProbeServer(VPCMCPServer):
    def _ensure_managers(self):
        self.ctx.vpc_manager = self.ctx.storage_manager = FakeBackend()

    async def _call_tool(self, ctx, params):
        result = await super()._call_tool(ctx, params)
        client = ctx.session.client_params
        capabilities = ctx.session.client_capabilities
        elicitation = capabilities.elicitation if capabilities else None
        if not isinstance(result, CallToolResult):
            outcome = "prompt sent, waiting for the answer"
        else:
            outcome = result.structured_content or result.content[0].text
        with LOG.open("a") as log:
            log.write(json.dumps({
                "time": time.strftime("%F %T"),
                "client": f"{client.client_info.name} {client.client_info.version}" if client else None,
                "protocol": ctx.protocol_version,
                "elicitation": elicitation.model_dump(exclude_none=True) if elicitation else None,
                "tool": params.name,
                "outcome": outcome,
            }) + "\n")
        return result


if __name__ == "__main__":
    asyncio.run(ProbeServer().run())
