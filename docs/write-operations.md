# Write operations

Write tools are listed only when `VPC_MCP_ALLOW_WRITE=true`.

Write tools are annotated `readOnlyHint: false` (`destructiveHint: true` for stop, reboot, detach and delete tools, including snapshot, clone, mount target and detach). Each one only previews the change unless you pass `confirm: true` (delete previews show the resource that would be removed, inbound rules open to `0.0.0.0/0` carry a warning, and deleting a snapshot whose source volume is gone warns that it may be the last copy; volume resizes, attaches across zones and mount target settings the API would reject fail before any request is sent); `dry_run: true` forces a preview even when `confirm` is true.

## Destructive actions ask you first

With `confirm: true`, deletes, stop, reboot, detach and tunnel-affecting VPN updates also prompt you through MCP elicitation, and run only if you approve. VPN connection updates prompt when they disable the connection or change its peer, pre-shared key or policies; IKE/IPsec policy updates prompt when a connection uses the policy.

If the client cannot show prompts, the action is refused and the error names the client and protocol version. Set `VPC_MCP_UNPROMPTED_DESTRUCTIVE=allow` to fall back to `confirm: true` alone. A client set to answer prompts automatically cannot be detected by the server.

To check a client, preview and then confirm a delete of a throwaway resource (for example an unused IKE policy): a prompt should appear, and declining it should change nothing. Tested 2026-12-30: Claude Code 2.1.358 and IBM Bob desktop show the prompt; Claude Desktop does not declare prompt support, so destructive actions are refused there unless you set the variable above.

VPN pre-shared keys are masked in all output. You still pass the key as an argument when creating or updating a connection, so it appears in the chat.
