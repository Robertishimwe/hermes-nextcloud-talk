"""Shared offline harness: sandboxed Hermes home, loopback-only sockets, fake Nextcloud.

Imported by every test module before anything else from Hermes.
"""
from __future__ import annotations
import asyncio
import hashlib
import hmac
import importlib.util
import inspect  # noqa: F401  (re-exported to the test modules)
import io  # noqa: F401  (re-exported to the test modules)
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch  # noqa: F401  (re-exported to the test modules)

# Isolation is installed BEFORE importing Hermes (which can read configuration).
ROOT = Path(__file__).resolve().parents[1]
SDK_PATH = os.environ.get("HERMES_SOURCE")
if SDK_PATH:
    sys.path.insert(0, str(Path(SDK_PATH).expanduser().resolve()))
SANDBOX = tempfile.TemporaryDirectory(prefix="isolated-", dir=ROOT / "tests")
os.environ.clear()
os.environ.update({"HOME": SANDBOX.name, "HERMES_HOME": SANDBOX.name,
                   "HERMES_GATEWAY_LOCK_DIR": str(Path(SANDBOX.name) / "locks"),
                   "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/local/bin:/usr/bin:/bin"})
sys.dont_write_bytecode = True
# Temporary files (voice conversions, caches) stay inside the sandbox too.
tempfile.tempdir = str(Path(SANDBOX.name) / "tmp")
Path(tempfile.tempdir).mkdir()


# Fail closed if a regression ever attempts non-loopback networking.
_original_connect = socket.socket.connect
_original_connect_ex = socket.socket.connect_ex
_original_getaddrinfo = socket.getaddrinfo
_original_bind = socket.socket.bind

def local_bind(sock, address):
    if sock.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in {"127.0.0.1", "::1"}:
        raise AssertionError("Offline tests forbid non-loopback listeners")
    return _original_bind(sock, address)

def local_connect(sock, address):
    if sock.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in {"127.0.0.1", "::1"}:
        raise AssertionError("Offline tests forbid non-loopback connections")
    return _original_connect(sock, address)

def local_connect_ex(sock, address):
    if sock.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in {"127.0.0.1", "::1"}:
        raise AssertionError("Offline tests forbid non-loopback connections")
    return _original_connect_ex(sock, address)

def local_resolve(host, *args, **kwargs):
    if host not in {"127.0.0.1", "::1", "localhost", None}:
        raise AssertionError("Offline tests forbid non-loopback DNS")
    return _original_getaddrinfo(host, *args, **kwargs)

socket.socket.connect = local_connect
socket.socket.connect_ex = local_connect_ex
socket.getaddrinfo = local_resolve
socket.socket.bind = local_bind

from aiohttp import ClientSession, ClientTimeout, web  # noqa: F401  (re-exported to the test modules)
from aiohttp.test_utils import TestServer
from multidict import CIMultiDict
from gateway.config import PlatformConfig
from gateway.platforms.base import BasePlatformAdapter, MessageType  # noqa: F401  (re-exported to the test modules)
from agent import secret_scope  # noqa: F401  (re-exported to the test modules)

spec = importlib.util.spec_from_file_location("nc_hardening", ROOT / "plugin" / "__init__.py",
                                            submodule_search_locations=[str(ROOT / "plugin")])
plugin = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = plugin
spec.loader.exec_module(plugin)
from nc_hardening import adapter as mod
from hermes_cli.plugins import PluginContext, PluginManager
from hermes_cli.plugins_manifest import parse_manifest_file
from gateway.platform_registry import platform_registry

# Match gateway startup: register the custom platform BEFORE constructing it.
manifest = parse_manifest_file(ROOT / "plugin" / "plugin.yaml", ROOT / "plugin", "user", "")
assert manifest is not None
manager = PluginManager()
plugin.register(PluginContext(manifest, manager))
assert platform_registry.is_registered("nextcloud_talk")

SECRET = "offline-fixture-not-a-production-secret"
NONCE = "n" * 64


def payload(actor="users/human", mid="123", room="test-room", text="hello", actor_type="Person"):
    return {"type": "Create", "actor": {"id": actor, "name": "Test Person", "type": actor_type},
            "target": {"id": room},
            "object": {"type": "Note", "id": mid, "name": "message",
                       "content": json.dumps({"message": text, "parameters": {}})}}


class Request:
    def __init__(self, value=None, nonce=NONCE, *, raw=None, signature=None):
        self.body = raw if raw is not None else json.dumps(value).encode()
        sig = hmac.new(SECRET.encode(), nonce.encode() + self.body, hashlib.sha256).hexdigest()
        self.headers = CIMultiDict({"X-Nextcloud-Talk-Random": nonce,
                                   "X-Nextcloud-Talk-Signature": signature or sig})

    async def read(self):
        return self.body


def ocs(data=None, *, code=200, status="ok"):
    return {"ocs": {"meta": {"status": status, "statuscode": code},
                    "data": {"id": 456} if data is None else data}}


class Harness(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.adapters = []
        self.servers = []
        self.received = []
        self.response_status = 201
        self.response_body = ocs()
        self.response_raw = None
        self.response_delay = 0
        self.response_headers = {}
        self.lookups = 0
        self.lookup_status = 200
        self.lookup_body = ocs({"type": 1})
        self.lookup_delay = 0
        self.lookup_raw = None
        # Fake helper-account file tree and file APIs.
        self.dav = {}
        self.dav_requests = []
        self.dav_delay = 0
        self.dav_chunked = False
        self.context = {}
        self.posted = []  # what the fake chat lists for the helper, as Talk would
        self.chat_limits = []
        self.search_hrefs = []
        self.search_status = 207
        self.put_status = 201
        self.mkcol_status = 201
        self.shares = []
        self.share_status = 200
        self.share_body = ocs({"id": 77})
        self.share_raw = None
        self.reactions = []
        self.reaction_status = 201

    async def asyncTearDown(self):
        for adapter in self.adapters:
            for task in list(adapter._background_tasks):
                task.cancel()
            if adapter._background_tasks:
                await asyncio.gather(*adapter._background_tasks, return_exceptions=True)
            await adapter.disconnect()
        for server in self.servers:
            await server.close()

    def make(self, **extra):
        values = {"base_url": "http://127.0.0.1:1", "bot_secret": SECRET,
                  "webhook_host": "127.0.0.1", "webhook_port": 0}
        values.update(extra)
        adapter = mod.NextcloudTalkAdapter(PlatformConfig(extra=values))
        adapter.PAIR_WINDOW = 0.05  # tests that need the real window set it themselves
        self.adapters.append(adapter)
        return adapter

    def admit(self, adapter, accepted=True):
        async def handoff(event):
            event._gateway_accepted = accepted
        adapter.handle_message = AsyncMock(side_effect=handoff)
        return adapter.handle_message

    async def post(self, adapter, value=None, **kwargs):
        return await adapter._handle_webhook(Request(payload() if value is None else value, **kwargs))

    async def server(self):
        async def send(request):
            body = await request.json()
            nonce = request.headers["X-Nextcloud-Talk-Bot-Random"]
            expected = hmac.new(SECRET.encode(), (nonce + body["message"]).encode(), hashlib.sha256).hexdigest()
            self.assertEqual(request.headers["X-Nextcloud-Talk-Bot-Signature"], expected)
            self.assertEqual(request.headers["Accept"], "application/json")
            self.assertEqual(request.headers["OCS-APIRequest"], "true")
            self.assertNotIn("Authorization", request.headers)
            self.received.append((request.path, body))
            self.posted.append({"id": 9000 + len(self.posted), "actorType": "bots", "message": body["message"],
                                "referenceId": body.get("referenceId", "")})
            if self.response_delay:
                await asyncio.sleep(self.response_delay)
            if self.response_raw is not None:
                return web.Response(status=self.response_status, body=self.response_raw,
                                    headers=self.response_headers)
            return web.json_response(self.response_body, status=self.response_status,
                                     headers=self.response_headers)

        async def room(request):
            self.lookups += 1
            self.assertTrue(request.headers.get("Authorization", "").startswith("Basic "))
            if self.lookup_delay:
                await asyncio.sleep(self.lookup_delay)
            if self.lookup_raw is not None:
                return web.Response(body=self.lookup_raw, status=self.lookup_status,
                                    content_type="application/xml")
            return web.json_response(self.lookup_body, status=self.lookup_status)

        def helper_auth(request):
            self.assertTrue(request.headers.get("Authorization", "").startswith("Basic "))

        async def context(request):
            helper_auth(request)
            key = (request.match_info["room"], request.match_info["mid"])
            value = self.context.get(key, 404)
            if isinstance(value, int):
                return web.json_response(ocs([], code=value, status="failure"), status=value)
            return web.json_response(ocs(value))

        async def search(request):
            helper_auth(request)
            self.dav_requests.append(("SEARCH", request.raw_path, await request.read()))
            responses = "".join(f"<d:response><d:href>{href}</d:href></d:response>" for href in self.search_hrefs)
            body = f'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">{responses}</d:multistatus>'
            return web.Response(status=self.search_status, body=body.encode(), content_type="application/xml")

        async def dav(request):
            helper_auth(request)
            path = request.match_info["path"]
            self.dav_requests.append((request.method, request.raw_path, request.match_info["user"]))
            if self.dav_delay:
                await asyncio.sleep(self.dav_delay)
            if request.method == "GET":
                if path not in self.dav:
                    return web.Response(status=404)
                if not self.dav_chunked:
                    return web.Response(body=self.dav[path], content_type="application/octet-stream")
                response = web.StreamResponse()
                response.enable_chunked_encoding()
                await response.prepare(request)
                data = self.dav[path]
                for start in range(0, len(data), 65536):
                    await response.write(data[start:start + 65536])
                await response.write_eof()
                return response
            if request.method == "MKCOL":
                return web.Response(status=self.mkcol_status)
            if request.method == "PUT":
                body = await request.read()
                status = self.put_status.pop(0) if isinstance(self.put_status, list) else self.put_status
                if status in (201, 204):
                    self.dav[path] = body
                return web.Response(status=status)
            if request.method == "DELETE":
                self.dav.pop(path, None)
                return web.Response(status=204)
            return web.Response(status=405)

        async def share(request):
            helper_auth(request)
            self.assertEqual(request.headers["OCS-APIRequest"], "true")
            self.shares.append(dict(await request.post()))
            if self.share_raw is not None:
                return web.Response(status=self.share_status, body=self.share_raw)
            return web.json_response(self.share_body, status=self.share_status)

        async def reaction(request):
            body = await request.json()
            nonce = request.headers["X-Nextcloud-Talk-Bot-Random"]
            expected = hmac.new(SECRET.encode(), (nonce + body["reaction"]).encode(), hashlib.sha256).hexdigest()
            self.assertEqual(request.headers["X-Nextcloud-Talk-Bot-Signature"], expected)
            self.assertNotIn("Authorization", request.headers)
            self.reactions.append((request.method, request.match_info["room"], request.match_info["mid"],
                                   body["reaction"]))
            return web.json_response(ocs({}), status=self.reaction_status if request.method == "POST" else 200)

        app = web.Application()
        app.router.add_route("*", "/ocs/v2.php/apps/spreed/api/v1/bot/{room}/reaction/{mid}", reaction)
        app.router.add_get("/ocs/v2.php/apps/spreed/api/v1/chat/{room}/{mid}/context", context)

        async def chat(request):
            helper_auth(request)
            limit = int(request.query.get("limit", "30"))
            self.chat_limits.append(limit)
            return web.json_response(ocs(self.posted[-limit:][::-1]))
        app.router.add_get("/ocs/v2.php/apps/spreed/api/v1/chat/{room}", chat)
        app.router.add_route("SEARCH", "/remote.php/dav/", search)
        app.router.add_route("*", "/remote.php/dav/files/{user}/{path:.*}", dav)
        app.router.add_post("/ocs/v2.php/apps/files_sharing/api/v1/shares", share)
        app.router.add_post("/ocs/v2.php/apps/spreed/api/v1/bot/{room}/message", send)
        app.router.add_get("/ocs/v2.php/apps/spreed/api/v4/room/{room}", room)
        server = TestServer(app, host="127.0.0.1")
        await server.start_server()
        self.servers.append(server)
        return str(server.make_url("/")).rstrip("/")

    async def connected(self, **extra):
        url = await self.server()
        adapter = self.make(base_url=url, **extra)
        self.assertTrue(await adapter.connect())
        return adapter


def run():
    try:
        unittest.main(verbosity=2)
    finally:
        # The status writer thread can still be writing into the sandbox.
        from gateway.status import flush_runtime_status
        flush_runtime_status(timeout=5)
        SANDBOX.cleanup()
