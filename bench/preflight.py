"""Pre-flight: load the plugin with the real environment and connect on a spare port.

Proves the new version starts with this server's settings (HTTPS check, helper
credentials, listener) without touching the running gateway. Prints no secrets.
"""
import asyncio
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, "/opt/hermes")
ROOT = Path(__file__).resolve().parents[1]
PLUGIN = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "plugin"
spec = importlib.util.spec_from_file_location("ncpre", PLUGIN / "__init__.py",
                                              submodule_search_locations=[str(PLUGIN)])
pkg = importlib.util.module_from_spec(spec)
sys.modules["ncpre"] = pkg
spec.loader.exec_module(pkg)
from gateway.config import PlatformConfig  # noqa: E402
from hermes_cli.plugins import PluginContext, PluginManager  # noqa: E402
from hermes_cli.plugins_manifest import parse_manifest_file  # noqa: E402

pkg.register(PluginContext(parse_manifest_file(PLUGIN / "plugin.yaml", PLUGIN, "user", ""),
                           PluginManager()))
from ncpre import adapter as mod  # noqa: E402


async def main():
    seed = pkg._env_enablement() or {}
    adapter = mod.NextcloudTalkAdapter(PlatformConfig(extra={**seed, "webhook_port": 18788,
                                                             "webhook_host": "127.0.0.1"}))
    print("helper files:", adapter._files is not None, "| reactions:", adapter._reactions_enabled())
    ok = await adapter.connect()
    print("connect:", ok)
    if ok:
        print("room type of home room:", await adapter._get_room_type(sys.argv[1]) if len(sys.argv) > 1 else "-")
        await adapter.disconnect()
        print("disconnect: ok")


asyncio.run(main())
