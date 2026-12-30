# MCP client setup

Build the image, then register it with Claude Desktop, IBM Bob desktop and Claude Code:

```bash
docker build -t ibmcloud-vpc-mcp:latest .
export IBMCLOUD_API_KEY=...            # needed the first time
mise run mcp:install -- --dry-run      # preview
mise run mcp:install                   # or name clients: desktop bob code
```

Existing config is kept and backed up. Desktop and Bob store the key in their config file (readable only by you); Claude Code reads it from your shell. Set `VPC_MCP_ALLOW_WRITE` or `VPC_MCP_UNPROMPTED_DESTRUCTIVE` before installing to pass them to Desktop and Bob. Quit Claude Desktop first, then reopen it.

To test in Claude Desktop with no other servers loaded (macOS):

```bash
mise run mcp:desktop-solo              # this server only; add --probe for a fake backend
mise run mcp:desktop-restore           # put your other servers back
```

To configure a client by hand instead:

## Manual setup: Claude Desktop

Add the following to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "ibmcloud-vpc": {
      "command": "docker",
      "args": [
        "run", "--rm", "-i",
        "-e", "IBMCLOUD_API_KEY",
        "ibmcloud-vpc-mcp:latest"
      ],
      "env": {
        "IBMCLOUD_API_KEY": "your_api_key_here"
      }
    }
  }
}
```

## Manual setup: Claude Code

```bash
claude mcp add ibmcloud-vpc -- docker run --rm -i -e IBMCLOUD_API_KEY=your_api_key_here ibmcloud-vpc-mcp:latest
```
