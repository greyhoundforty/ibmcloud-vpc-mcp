#!/usr/bin/env python3
"""Register this MCP server (the Docker image) with Claude Desktop, IBM Bob desktop and Claude Code.

    python scripts/install_mcp.py [desktop] [bob] [code] [--dry-run] [--image NAME]

Desktop and Bob do not see your shell, so their config holds the variables: IBMCLOUD_API_KEY (required
the first time) and, when set, VPC_MCP_ALLOW_WRITE and VPC_MCP_UNPROMPTED_DESTRUCTIVE. Claude Code
inherits them from the shell it runs in, so nothing secret is stored for it.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Tuple

SERVER = "ibmcloud-vpc"
IMAGE = "ibmcloud-vpc-mcp:latest"
PASSED_VARS = ("IBMCLOUD_API_KEY", "VPC_MCP_ALLOW_WRITE", "VPC_MCP_UNPROMPTED_DESTRUCTIVE")
CLIENTS = ("desktop", "bob", "code")


class InstallError(Exception):
    pass


def config_path(client: str, home: Path, platform: str = sys.platform) -> Path:
    if client == "bob":
        return home / ".bob" / "settings" / "mcp.json"
    if platform == "darwin":
        base = home / "Library" / "Application Support"
    elif platform == "win32":
        base = home / "AppData" / "Roaming"
    else:
        base = home / ".config"
    return base / "Claude" / "claude_desktop_config.json"


def docker_args(names: List[str], image: str) -> List[str]:
    return ["run", "--rm", "-i", *(part for name in names for part in ("-e", name)), image]


def _write_private(path: Path, text: str) -> None:
    """The file holds an API key, so only the owner may read it."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(text)
    path.chmod(0o600)


def read_config(path: Path) -> Tuple[str, Dict[str, Any]]:
    """The file's text and parsed content (empty when it does not exist)."""
    original = path.read_text() if path.exists() else ""
    try:
        return original, json.loads(original or "{}")
    except json.JSONDecodeError as e:
        raise InstallError(f"{path} is not valid JSON ({e}); fix it first") from e


def server_entry(existing: Mapping[str, Any], env: Mapping[str, str], image: str = IMAGE) -> Dict[str, Any]:
    """This server's config entry, keeping the existing entry's other fields and variables."""
    entry = dict(existing)
    values: Dict[str, str] = dict(existing.get("env", {}))
    values.update({name: env[name] for name in PASSED_VARS if env.get(name)})
    if not values.get("IBMCLOUD_API_KEY"):
        raise InstallError("Set IBMCLOUD_API_KEY in your environment, then run this again")
    names = [name for name in PASSED_VARS if name in values]
    entry.update(command="docker", args=docker_args(names, image), env=values)
    for remote_only in ("url", "type", "headers"):
        entry.pop(remote_only, None)
    return entry


def install_json(client: str, home: Path, env: Mapping[str, str], image: str = IMAGE,
                 dry_run: bool = False, platform: str = sys.platform) -> str:
    path = config_path(client, home, platform)
    if not path.parent.is_dir():
        return f"{client}: not installed ({path.parent} does not exist), skipped"

    original, config = read_config(path)
    servers = config.setdefault("mcpServers", {})
    entry = server_entry(servers.get(SERVER, {}), env, image)
    servers[SERVER] = entry

    if dry_run:
        shown = {**entry, "env": {name: "********" for name in entry["env"]}}
        return f"{client}: would write {SERVER} to {path}:\n{json.dumps(shown, indent=2)}"

    note = ""
    if original:
        backup = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%dT%H%M%S')}")
        _write_private(backup, original)
        note = f" (backup: {backup.name})"
    _write_private(path, json.dumps(config, indent=2) + "\n")
    return f"{client}: wrote {SERVER} to {path}{note}. Restart the app."


def _run(command: List[str]) -> int:
    return subprocess.run(command, capture_output=True).returncode


def install_code(env: Mapping[str, str], image: str = IMAGE, dry_run: bool = False,
                 run: Callable[[List[str]], int] = _run, which=shutil.which) -> str:
    if not which("claude"):
        return "code: not installed (no claude command), skipped"
    add = ["claude", "mcp", "add", "--scope", "user", SERVER, "--",
           "docker", *docker_args(list(PASSED_VARS), image)]
    if dry_run:
        return f"code: would run: {' '.join(add)}"
    # `add` refuses to replace an entry; removing one that is not there fails harmlessly.
    run(["claude", "mcp", "remove", "--scope", "user", SERVER])
    if run(add):
        raise InstallError(f"`claude mcp add` failed; run it yourself: {' '.join(add)}")
    return f"code: added {SERVER} (user scope). It reads {', '.join(PASSED_VARS)} from your shell."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("clients", nargs="*", help=f"any of {', '.join(CLIENTS)} (default: all)")
    parser.add_argument("--image", default=IMAGE, help=f"Docker image (default {IMAGE})")
    parser.add_argument("--dry-run", action="store_true", help="show the change without making it")
    options = parser.parse_args()
    unknown = set(options.clients) - set(CLIENTS)
    if unknown:
        parser.error(f"unknown client: {', '.join(sorted(unknown))}")

    failed = False
    for client in options.clients or CLIENTS:
        try:
            if client == "code":
                print(install_code(os.environ, options.image, options.dry_run))
            else:
                print(install_json(client, Path.home(), os.environ, options.image, options.dry_run))
        except InstallError as e:
            print(f"{client}: {e}", file=sys.stderr)
            failed = True
    if shutil.which("docker") and _run(["docker", "image", "inspect", options.image]):
        print(f"Note: image {options.image} was not found. Build it: docker build -t {options.image} .")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
