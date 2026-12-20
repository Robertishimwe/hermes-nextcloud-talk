"""Live check of the helper-account file path against the real server.

Uses the helper's private note-to-self room, so nobody else sees anything.
Uploads a PNG, shares it with a caption, finds the resulting chat message,
resolves the path the way inbound attachments do, downloads it, compares,
then deletes the upload. Prints no credentials.
"""
import asyncio
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, "/opt/hermes")
ROOT = Path("/opt/data/work/hermes-nctalk")
spec = importlib.util.spec_from_file_location("nclive", ROOT / "plugin" / "__init__.py",
                                              submodule_search_locations=[str(ROOT / "plugin")])
pkg = importlib.util.module_from_spec(spec)
sys.modules["nclive"] = pkg
spec.loader.exec_module(pkg)
from nclive import adapter as mod  # noqa: E402
from nclive.files import file_parameter  # noqa: E402
from aiohttp import ClientSession  # noqa: E402
from gateway.config import PlatformConfig  # noqa: E402
from hermes_cli.plugins import PluginContext, PluginManager  # noqa: E402
from hermes_cli.plugins_manifest import parse_manifest_file  # noqa: E402

pkg.register(PluginContext(parse_manifest_file(ROOT / "plugin" / "plugin.yaml", ROOT / "plugin", "user", ""),
                           PluginManager()))



def png_bytes():
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))


PNG = png_bytes()


def env(name):
    for line in Path("/opt/data/.env").read_text().splitlines():
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip('"')
    return ""


async def main():
    room = sys.argv[1]
    adapter = mod.NextcloudTalkAdapter(PlatformConfig(extra={
        "base_url": env("NC_TALK_BASE_URL"), "bot_secret": "unused",
        "api_user": env("NC_TALK_API_USER"), "api_password": env("NC_TALK_API_PASSWORD"),
        "upload_folder": "Talk/Hermes-livecheck"}))
    files = adapter._files
    report = {}
    async with ClientSession(timeout=adapter._http_timeout) as session:
        adapter._session = session
        local = Path(os.environ.get("TMPDIR", "/tmp")) / "livecheck.png"
        local.write_bytes(PNG)
        t0 = time.monotonic()
        share_id = await files.upload_and_share(room, str(local), name="livecheck.png", caption="live check")
        report["upload_share_s"] = round(time.monotonic() - t0, 3)
        report["share_id"] = share_id
        await asyncio.sleep(1)
        url = f"{adapter._base_url}/ocs/v2.php/apps/spreed/api/v1/chat/{room}?lookIntoFuture=0&limit=5&format=json"
        async with session.get(url, headers=files._ocs_headers()) as response:
            messages = mod._ocs_envelope(await adapter._read_json(response))
        message = next(m for m in messages if isinstance(m.get("messageParameters"), dict)
                       and any(isinstance(p, dict) and p.get("type") == "file" for p in m["messageParameters"].values()))
        param = next(p for p in message["messageParameters"].values() if isinstance(p, dict) and p.get("type") == "file")
        report["message"] = {"id": message["id"], "text": message["message"], "systemMessage": message.get("systemMessage"),
                             "file_keys": sorted(param), "path": param.get("path"), "mimetype": param.get("mimetype")}
        file = file_parameter(param)
        report["path_from_chat"] = await files._path_from_chat(room, message["id"], file["id"])
        report["path_from_search"] = await files._path_from_search(file["id"])
        t0 = time.monotonic()
        data = await files.download(room, message["id"], file)
        report["download_s"] = round(time.monotonic() - t0, 3)
        report["download_matches"] = data == PNG
        await files._delete(report["path_from_search"] or param.get("path"))
        async with session.request("PROPFIND", files._dav_url("Talk/Hermes-livecheck"), headers=files._headers(Depth="1")) as r:
            report["folder_status_after_delete"] = r.status
        await files._delete("Talk/Hermes-livecheck")
        adapter._session = None
    print(json.dumps(report, indent=1))


asyncio.run(main())
