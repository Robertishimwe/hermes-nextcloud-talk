"""Shared offline harness: sandboxed Hermes home, loopback-only sockets, fake Nextcloud.

Imported by every test module before anything else from Hermes.
"""
from __future__ import annotations
import asyncio
import hashlib
import hmac
import importlib.util
import inspect
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

# Isolation is installed BEFORE importing Hermes (which can read configuration).
ROOT = Path(__file__).resolve().parents[1]
SDK_PATH = os.environ.get("HERMES_SOURCE")
if SDK_PATH:
    sys.path.insert(0, str(Path(SDK_PATH).expanduser().resolve()))
SANDBOX = tempfile.TemporaryDirectory(prefix="isolated-", dir=ROOT / "tests")
os.environ.clear()
os.environ.update({"HOME": SANDBOX.name, "HERMES_HOME": SANDBOX.name,
                   "HERMES_GATEWAY_LOCK_DIR": str(Path(SANDBOX.name) / "locks"),
                   "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
sys.dont_write_bytecode = True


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

from aiohttp import ClientSession, ClientTimeout, web
from aiohttp.test_utils import TestServer
from multidict import CIMultiDict
from gateway.config import PlatformConfig
from gateway.platforms.base import BasePlatformAdapter, MessageType
from agent import secret_scope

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

        app = web.Application()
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
