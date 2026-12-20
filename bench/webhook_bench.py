"""Webhook benchmarks (definition of done, section E).

    python bench/webhook_bench.py <plugin_dir> [--out file.json]

Starts the adapter on loopback with a fake Nextcloud and an instant gateway
handoff, so the numbers are the adapter's own cost. Client and server share
one process and one event loop; compare versions with the same script.

E1  ack latency, text and attachment webhooks: 2000 signed requests, 50 concurrent
E2  forged-signature rejection throughput: 5000 requests, 50 concurrent
E3  RSS growth after 50 000 unique signed requests
"""
import argparse
import asyncio
import gc
import hashlib
import hmac
import importlib.util
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="bench-home-")
for key in [k for k in os.environ if k.startswith("NC_TALK_")]:
    del os.environ[key]  # the environment would override the bench settings
os.environ.update({"HOME": HOME, "HERMES_HOME": HOME})
sys.path.insert(0, os.environ.get("HERMES_SOURCE", "/opt/hermes"))

from aiohttp import ClientSession, ClientTimeout, TCPConnector, web  # noqa: E402
from aiohttp.test_utils import TestServer  # noqa: E402
from gateway.config import PlatformConfig  # noqa: E402
from hermes_cli.plugins import PluginContext, PluginManager  # noqa: E402
from hermes_cli.plugins_manifest import parse_manifest_file  # noqa: E402

SECRET = "bench-secret-not-real"
SKIP_MEMORY = False


def load(plugin_dir):
    plugin_dir = Path(plugin_dir).resolve()
    spec = importlib.util.spec_from_file_location("ncbench", plugin_dir / "__init__.py",
                                                  submodule_search_locations=[str(plugin_dir)])
    pkg = importlib.util.module_from_spec(spec)
    sys.modules["ncbench"] = pkg
    spec.loader.exec_module(pkg)
    pkg.register(PluginContext(parse_manifest_file(plugin_dir / "plugin.yaml", plugin_dir, "user", ""), PluginManager()))
    from ncbench import adapter
    return adapter


def rss_mb():
    with open("/proc/self/statm") as handle:
        return int(handle.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1024 / 1024


def body(mid, files=False):
    params = {}
    message = "hello"
    kind, name = "Create", "message"
    if files:
        kind, name, message = "Activity", "file_shared", "{file}"
        params = {"file": {"type": "file", "id": "42", "name": "cat.png", "mimetype": "image/png", "size": "10"}}
    return json.dumps({"type": kind, "actor": {"id": "users/human", "name": "Human", "type": "Person"},
                       "target": {"id": "bench-room"},
                       "object": {"type": "Note", "id": str(mid), "name": name,
                                  "content": json.dumps({"message": message, "parameters": params})}}).encode()


def headers(raw, nonce, forged=False):
    sig = "0" * 64 if forged else hmac.new(SECRET.encode(), nonce.encode() + raw, hashlib.sha256).hexdigest()
    return {"X-Nextcloud-Talk-Random": nonce, "X-Nextcloud-Talk-Signature": sig, "Content-Type": "application/json"}


async def fire(client, url, requests, concurrency):
    latencies, statuses = [], {}
    queue = iter(requests)

    async def worker():
        for raw, head in queue:
            started = time.perf_counter()
            async with client.post(url, data=raw, headers=head) as response:
                await response.read()
                statuses[response.status] = statuses.get(response.status, 0) + 1
            latencies.append((time.perf_counter() - started) * 1000)

    started = time.perf_counter()
    await asyncio.gather(*(worker() for _ in range(concurrency)))
    return latencies, statuses, time.perf_counter() - started


def summary(latencies, statuses, elapsed):
    ordered = sorted(latencies)
    return {"n": len(ordered), "p50_ms": round(statistics.median(ordered), 2),
            "p99_ms": round(ordered[int(len(ordered) * 0.99) - 1], 2), "max_ms": round(ordered[-1], 2),
            "req_per_s": round(len(ordered) / elapsed), "statuses": statuses}


async def main(plugin_dir):
    mod = load(plugin_dir)

    async def nextcloud(request):  # room lookups and anything else: fast, empty
        return web.json_response({"ocs": {"meta": {"status": "ok", "statuscode": 200}, "data": {"type": 2}}})

    app = web.Application()
    app.router.add_route("*", "/{tail:.*}", nextcloud)
    fake = TestServer(app, host="127.0.0.1")
    await fake.start_server()
    adapter = mod.NextcloudTalkAdapter(PlatformConfig(extra={
        "base_url": str(fake.make_url("")).rstrip("/"), "bot_secret": SECRET, "webhook_host": "127.0.0.1",
        "webhook_port": 0, "api_user": "helper", "api_password": "pw"}))

    async def handoff(event):
        event._gateway_accepted = True
    adapter.handle_message = handoff
    assert await adapter.connect()
    port = adapter._site._server.sockets[0].getsockname()[1]
    url = f"http://127.0.0.1:{port}/nextcloud-talk-webhook"
    results = {"plugin": str(Path(plugin_dir).resolve()), "python": sys.version.split()[0]}
    async with ClientSession(connector=TCPConnector(limit=100), timeout=ClientTimeout(total=30)) as client:
        # warm-up
        await fire(client, url, [(body(i), headers(body(i), f"w{i:063d}")) for i in range(200)], 20)
        serial = [(body(5_000 + i), headers(body(5_000 + i), f"s{i:063d}")) for i in range(1000)]
        results["E1_text_serial"] = summary(*await fire(client, url, serial, 1))
        text = [(body(10_000 + i), headers(body(10_000 + i), f"t{i:063d}")) for i in range(2000)]
        results["E1_text"] = summary(*await fire(client, url, text, 50))
        if hasattr(adapter, "_media_tasks"):
            adapter._admit_media = lambda *a, **k: asyncio.sleep(0)
            adapter.MAX_MEDIA_TASKS = 10_000
            media = [(body(20_000 + i, True), headers(body(20_000 + i, True), f"m{i:063d}")) for i in range(2000)]
            results["E1_media"] = summary(*await fire(client, url, media, 50))
        forged = [(body(30_000 + i), headers(body(30_000 + i), f"f{i:063d}", forged=True)) for i in range(5000)]
        results["E2_forged"] = summary(*await fire(client, url, forged, 50))
        if SKIP_MEMORY:
            await adapter.disconnect()
            await fake.close()
            return results
        gc.collect()
        before = rss_mb()
        for start in range(0, 50_000, 5000):
            batch = [(body(100_000 + i), headers(body(100_000 + i), f"r{i:063d}")) for i in range(start, start + 5000)]
            await fire(client, url, batch, 50)
        gc.collect()
        results["E3_memory"] = {"requests": 50_000, "rss_before_mb": round(before, 1),
                                "rss_after_mb": round(rss_mb(), 1), "growth_mb": round(rss_mb() - before, 1),
                                "nonce_cache": len(adapter._seen_nonces.entries),
                                "event_cache": len(adapter._seen_events.entries)}
    await adapter.disconnect()
    await fake.close()
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("plugin_dir")
    parser.add_argument("--out")
    parser.add_argument("--skip-memory", action="store_true")
    args = parser.parse_args()
    SKIP_MEMORY = args.skip_memory
    import logging
    logging.disable(logging.WARNING)
    out = asyncio.run(main(args.plugin_dir))
    text = json.dumps(out, indent=1)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n")
