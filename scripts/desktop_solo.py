#!/usr/bin/env python3
"""Restart Claude Desktop with only this MCP server configured (macOS).

    python scripts/desktop_solo.py [--probe]     # quit, back up, write, relaunch
    python scripts/desktop_solo.py --restore     # quit, put your config back, relaunch

--probe registers scripts/prompt_probe.py (fake backend) instead of the real server. Settings other
than mcpServers are kept. The config from before the first run is saved until you restore it.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Mapping

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import install_mcp  # noqa: E402

PROBE = "vpc-probe"


class ClaudeDesktop:
    def _running(self) -> bool:
        return subprocess.run(["pgrep", "-x", "Claude"], capture_output=True).returncode == 0

    def _wait_until_gone(self, seconds: int) -> bool:
        for _ in range(seconds * 2):
            if not self._running():
                return True
            time.sleep(0.5)
        return False

    def quit(self) -> None:
        """Ask the app to quit, then force it; it must be gone before its config is written."""
        if not self._running():
            return
        subprocess.run(["osascript", "-e", 'quit app "Claude"'], capture_output=True)
        if not self._wait_until_gone(10):
            subprocess.run(["pkill", "-x", "Claude"], capture_output=True)
            if not self._wait_until_gone(5):
                raise install_mcp.InstallError("Claude Desktop is still running; quit it and try again")

    def launch(self) -> None:
        subprocess.run(["open", "-a", "Claude"], check=True)


def saved_path(path: Path) -> Path:
    return path.with_name(f"{path.name}.before-solo")


def _config_for(path: Path, env: Mapping[str, str], probe: bool, image: str) -> Dict[str, Any]:
    _, config = install_mcp.read_config(path)
    if probe:
        entry = {"command": str(ROOT / ".venv" / "bin" / "python"), "args": [str(ROOT / "scripts" / "prompt_probe.py")]}
        override = "VPC_MCP_UNPROMPTED_DESTRUCTIVE"
        if env.get(override):
            entry["env"] = {override: env[override]}
        return {**config, "mcpServers": {PROBE: entry}}
    existing = config.get("mcpServers", {}).get(install_mcp.SERVER)
    if existing is None and saved_path(path).exists():
        # A previous --probe run removed the entry; its key is still in the saved config.
        existing = install_mcp.read_config(saved_path(path))[1].get("mcpServers", {}).get(install_mcp.SERVER)
    entry = install_mcp.server_entry(existing or {}, env, image)
    return {**config, "mcpServers": {install_mcp.SERVER: entry}}


def solo(path: Path, env: Mapping[str, str], app, probe: bool = False, image: str = install_mcp.IMAGE) -> str:
    _config_for(path, env, probe, image)  # fail on a bad config or missing key before quitting the app
    app.quit()
    original, _ = install_mcp.read_config(path)  # the app may have rewritten it while quitting
    config = _config_for(path, env, probe, image)
    if original and not saved_path(path).exists():
        install_mcp._write_private(saved_path(path), original)
    install_mcp._write_private(path, json.dumps(config, indent=2) + "\n")
    app.launch()
    name, = config["mcpServers"]
    return f"Claude Desktop restarted with only {name}. Undo with: mise run mcp:desktop-restore"


def restore(path: Path, app) -> str:
    saved = saved_path(path)
    if not saved.exists():
        raise install_mcp.InstallError(f"Nothing to restore: {saved} does not exist")
    app.quit()
    _, current = install_mcp.read_config(path)
    _, original = install_mcp.read_config(saved)
    # Keep settings changed since; only the server list goes back.
    merged = {**original, **current, "mcpServers": original.get("mcpServers", {})}
    install_mcp._write_private(path, json.dumps(merged, indent=2) + "\n")
    saved.unlink()
    app.launch()
    return "Claude Desktop restarted with your previous MCP servers."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--probe", action="store_true", help="use the fake-backend prompt probe")
    group.add_argument("--restore", action="store_true", help="put the saved config back")
    options = parser.parse_args()
    if sys.platform != "darwin":
        print("This task only supports macOS.", file=sys.stderr)
        return 1
    path = install_mcp.config_path("desktop", Path.home())
    try:
        if options.restore:
            print(restore(path, ClaudeDesktop()))
        else:
            print(solo(path, os.environ, ClaudeDesktop(), options.probe))
    except install_mcp.InstallError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
