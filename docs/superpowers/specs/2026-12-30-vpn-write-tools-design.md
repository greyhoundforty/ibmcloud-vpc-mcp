# Site-to-site VPN write tools and destructive-action prompts

Beads: epic `ibmcloud-vpc-mcp-ehj`, prompt work `ibmcloud-vpc-mcp-yj8`.

## Intent
Expand the server: site-to-site VPN is read-only today. Make sure a person, not only
the model, approves destructive actions. IAM decides what the API key may do.

## Goals
- Create, update and delete VPN gateways, connections, IKE policies and IPsec policies.
- Add local and peer CIDRs to policy-mode connections.
- Prompt the user before every destructive action, existing tools included.
- No VPN tool output contains a pre-shared key.

## Non-goals
- Client-to-site VPN servers.
- Removing connection CIDRs.
- Permission checks beyond what IAM already does.

## Constraints
- Python, `mcp==2.4.1` low-level `Server`, `ibm-vpc==0.28.0`.
- Writes stay hidden unless `VPC_MCP_ALLOW_WRITE` is set.
- Target clients: Claude Desktop, Claude Code, IBM Bob desktop.

## Approaches
1. **Separate tools with named arguments** (chosen). Mode mistakes are caught before
   any request, and secrets are easy to mask. More code.
2. **Tools that accept a raw API payload.** Less code, but no early checks and masking
   is fragile.

For prompts: **MCP elicitation** (chosen) asks the user directly. `confirm=true` alone
is set by the model; client-side tool approval varies and the server cannot verify it.

## Tools
New `tools/write_vpn.py`; API calls in `utils.py`.

| Resource | Create | Update | Delete |
|---|---|---|---|
| VPN gateway | route or policy mode: subnet, name, resource group | name only | yes |
| Connection | peer address or FQDN, psk, IKE/IPsec policy, dead peer detection, admin state, establish mode; CIDRs (policy mode); distribute_traffic, routing_protocol (route mode) | name, peer, psk, policies, dead peer detection, admin state, establish mode, distribute_traffic | yes |
| IKE / IPsec policy | crypto settings, key lifetime, name, resource group | same settings | yes |
| Connection CIDRs | add local, add peer | | |

All keep the existing preview behavior: nothing happens without `confirm=true`, and
`dry_run=true` always previews. Delete previews show the resource; a gateway preview
lists its connections.

## Pre-shared keys
Mask `psk` in list and get results, previews, write results and error text. The key is
still passed in as an argument, so it appears in the chat on create or update.

## Destructive-action prompt
**Applies to**
- The 11 existing destructive tools.
- VPN deletes.
- Connection updates that set `admin_state_up=false` or change peer, psk or a policy.
- IKE/IPsec policy updates when a connection uses the policy.

**Flow.** Without `confirm=true`: preview, as today. With it: the server asks the user,
showing action, resource name, ID, region and effect. It executes only on accept.
Decline or cancel changes nothing.

**Protocol.** Check the client declared form elicitation. On 2026-07-28 return
`InputRequiredResult`; on older versions call `ctx.session.elicit_form`. The answer must
be bound to the tool name and arguments (signed `request_state`), so an approval cannot
be reused for a different call. An approval is single use, and a changed preview (status fields aside)
asks again.

**No prompt support.** Refuse, naming the client and protocol version. Setting
`VPC_MCP_UNPROMPTED_DESTRUCTIVE=allow` restores confirm-only behavior and says in the
result that no prompt was shown. Default is refuse.

This changes existing behavior: destructive tools stop working on clients that cannot
prompt until that variable is set.

**Limit.** A client can be configured to answer prompts automatically; the server
cannot detect that.

## Testing
- Unit tests: accept, decline, cancel, unsupported client, override, changed arguments
  on retry, both protocol paths, psk masking, payloads against the SDK.
- Manual, per client, on a throwaway resource. Support is unverified until then.

| Client | Prompt shown | Decline blocks | Protocol version |
|---|---|---|---|
| Claude Code 2.1.358 | yes | yes | 2026-07-28 |
| Claude Desktop (`local-agent-mode-* 1.0.0`) | no | refused | 2025-11-25 |
| IBM Bob desktop (`mcp-use 2.4.5`) | yes | yes | 2025-11-25 |

## Order
1. Prompt (`yj8`). 2. psk masking. 3. Gateways, policies. 4. Connections, CIDRs.
5. Deletes. 6. README and tool map.

## Left to the builder
Argument names, prompt wording, how the request context reaches `_gate`.
