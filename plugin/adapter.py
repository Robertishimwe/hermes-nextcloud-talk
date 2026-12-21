"""Nextcloud Talk bot transport, with bounded authenticated admission.

Inbound HMAC covers random + raw body. Outbound HMAC covers random + text.
Dedupe acknowledges gateway admission, NOT completion of the agent's reply.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict, namedtuple
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from urllib.parse import quote, urlsplit
from weakref import WeakValueDictionary

from aiohttp import BasicAuth, ClientError, ClientSession, ClientTimeout, TCPConnector, web
try:
    from aiohttp import encode_basic_auth
except ImportError:  # aiohttp 3.9-era compatibility
    def encode_basic_auth(login, password):
        return BasicAuth(login, password).encode()
from gateway.config import Platform, PlatformConfig
from gateway.platforms.base import BasePlatformAdapter, MessageEvent, MessageType, SendResult

from .files import HelperFiles, file_parameters
from .media import MediaSendMixin, build_media_event, render
from .pairing import PairingMixin
from .prompts import ReactionsMixin
from .protocol import ocs_data, origin, parse_xml, positive_id, published_age, room_token
from .settings import boolean, setting

logger = logging.getLogger(__name__)
# The SDK lock permits same-PID reentry; also prevent duplicate multiplex adapters.
_OWNERS = WeakValueDictionary()


class _TTLCache:
    """Insertion-ordered TTL cache: bounded entries, amortized O(1) expiration."""
    def __init__(self, limit, ttl):
        self.limit, self.ttl = limit, ttl
        self.entries = OrderedDict()

    def get(self, key):
        now = time.monotonic()
        while self.entries:
            _, (_, expires) = next(iter(self.entries.items()))
            if expires > now:
                break
            self.entries.popitem(last=False)
        item = self.entries.get(key)
        return item[0] if item else None

    def put(self, key, value=True):
        self.get(key)
        self.entries.pop(key, None)
        self.entries[key] = (value, time.monotonic() + self.ttl)
        while len(self.entries) > self.limit:
            self.entries.popitem(last=False)


Inbound = namedtuple("Inbound", "kind room message_id text user_id name is_bot actor_id files emoji")


_drop_logged = {}


def note_drop(reason):
    """Say once per reason and minute why a webhook was dropped, so floods stay quiet."""
    now = time.monotonic()
    if now - _drop_logged.get(reason, -60.0) >= 60.0:
        _drop_logged[reason] = now
        logger.warning("[nextcloud-talk] Webhook dropped: %s", reason)


def note_ignored(reason, **facts):
    """Log each signed webhook we accept but do not hand to the agent. Facts are
    event types and names only, never message text, ids or actors."""
    detail = " ".join(f"{k}={v!r}" for k, v in facts.items())
    logger.info("[nextcloud-talk] Webhook ignored: %s %s", reason, detail)


class NextcloudTalkAdapter(PairingMixin, ReactionsMixin, MediaSendMixin, BasePlatformAdapter):
    REPLAY_TTL = 300
    MAX_EVENT_AGE = 600
    MAX_CLOCK_SKEW = 120
    EVENT_TTL = 3600
    CACHE_LIMIT = 4096
    MAX_INFLIGHT = 128
    MAX_BODY_BYTES = 1024 * 1024
    ROOM_CACHE_TTL = 900
    ROOM_CACHE_LIMIT = 1024
    LOOKUP_BACKOFF = 30
    LOOKUP_BACKOFF_MAX = 300
    MAX_MEDIA_TASKS = 32
    MEDIA_CONCURRENCY = 4

    def __init__(self, config: PlatformConfig):
        super().__init__(config, Platform("nextcloud_talk"))
        extra = config.extra or {}
        self._base_url = str(setting(extra, "base_url")).strip().rstrip("/")
        self._secret = str(setting(extra, "bot_secret")).encode()
        self._api_user = str(setting(extra, "api_user")).strip()
        self._api_pass = str(setting(extra, "api_password")).strip()
        self._host = str(setting(extra, "webhook_host", "0.0.0.0"))
        self._port = int(setting(extra, "webhook_port", 8788))
        self._path = str(setting(extra, "webhook_path", "/nextcloud-talk-webhook"))
        self._ignore_bots = boolean(setting(extra, "ignore_bots", True))
        self._seen_nonces = _TTLCache(self.CACHE_LIMIT, self.REPLAY_TTL)
        self._seen_events = _TTLCache(self.CACHE_LIMIT, self.EVENT_TTL)
        self._pending_nonces = set()
        self._pending_events = set()
        self._room_type_cache = _TTLCache(self.ROOM_CACHE_LIMIT, self.ROOM_CACHE_TTL)
        self._lookup_lock = asyncio.Lock()
        self._lookup_retry_at = 0.0
        self._lookup_failures = 0
        self._http_timeout = ClientTimeout(total=20, connect=5, sock_connect=5, sock_read=15)
        self._lookup_timeout = ClientTimeout(total=5, connect=2, sock_connect=2, sock_read=3)
        self._session = None
        self._runner = None
        self._site = None
        self._owned_identity = None
        self._lifecycle_lock = asyncio.Lock()
        self._helper_actor = f"users/{self._api_user}" if self._api_user else None
        max_mb = int(setting(extra, "max_attachment_mb", 25))
        if not 1 <= max_mb <= 1024:
            raise ValueError("max_attachment_mb must be between 1 and 1024")
        self._files = None
        if self._api_user and self._api_pass:
            self._files = HelperFiles(self, self._api_user, self._api_pass, max_bytes=max_mb * 1024 * 1024,
                                      upload_folder=setting(extra, "upload_folder", "Talk/Hermes"))
        self._init_reactions(boolean(setting(extra, "reactions", True), "reactions"))
        # Talk gives a webhook 5 s, so attachments are fetched after the 200.
        self._media_tasks = set()
        self._media_slots = asyncio.Semaphore(self.MEDIA_CONCURRENCY)
        self._init_pairing()

    def holds_unadmitted_input(self):
        return bool(self._media_tasks)

    def _make_random(self):
        return secrets.token_hex(32)

    def _sign_outbound(self, random_value, text):
        return hmac.new(self._secret, (random_value + text).encode(), hashlib.sha256).hexdigest()

    def _verify_inbound(self, random_header, raw_body, signature):
        # Random is opaque, NOT hex-only. NC uses a random alphabet, while its
        # verifier requires >=32 bytes. Permit bounded visible ASCII, including
        # base64 punctuation; do not infer entropy from formatting.
        if (not isinstance(random_header, str)
                or not re.fullmatch(r"[\x21-\x7e]{32,256}", random_header)
                or not isinstance(signature, str)
                or not re.fullmatch(r"[a-fA-F0-9]{64}", signature)
                or not self._secret):
            return False
        expected = hmac.new(self._secret, random_header.encode("ascii") + raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature.lower())

    @staticmethod
    def _parse_message(raw_body):
        """An ``Inbound`` for messages, file shares and added reactions; None for the rest."""
        payload = json.loads(raw_body)
        if not isinstance(payload, dict) or not isinstance(payload.get("type"), str):
            raise ValueError("Invalid event")
        kind = payload["type"]
        if kind not in {"Create", "Activity", "Like"}:
            note_ignored("event type not handled", type=kind[:32])
            return None
        # The timestamp is inside the signed body, so a captured request cannot
        # be replayed once the nonce and event caches have forgotten it.
        if payload.get("published") is not None:
            age = published_age(payload["published"])
            if age > NextcloudTalkAdapter.MAX_EVENT_AGE or age < -NextcloudTalkAdapter.MAX_CLOCK_SKEW:
                note_drop("signed timestamp outside the accepted window (check the server clocks)")
                return None
        actor, target, obj = (payload.get(k) for k in ("actor", "target", "object"))
        if not all(isinstance(v, dict) for v in (actor, target, obj)):
            raise ValueError("Invalid message shape")
        if not isinstance(obj.get("type", "Note"), str):
            raise ValueError("Invalid object type")
        if obj.get("type", "Note") != "Note":
            note_ignored("object is not a Note", type=kind, object_type=obj["type"][:32])
            return None
        actor_id = actor.get("id")
        if not isinstance(actor_id, str) or not 1 <= len(actor_id) <= 512 or any(ord(c) < 32 for c in actor_id):
            raise ValueError("Invalid actor")
        actor_name = actor.get("name", actor_id)
        actor_type = actor.get("type", "Person")
        if not isinstance(actor_name, str) or not isinstance(actor_type, str):
            raise ValueError("Invalid actor metadata")
        room = room_token(target.get("id"))
        message_id = positive_id(obj.get("id"))
        is_bot = actor_id.startswith("bots/") or actor_type in {"Application", "Service"}
        # Preserve guests/bots namespaces; only remove the leading users/ prefix.
        user_id = actor_id.removeprefix("users/")
        if not user_id:
            raise ValueError("Empty user identity")
        if kind == "Like":
            emoji = payload.get("content")
            if not isinstance(emoji, str) or not 0 < len(emoji) <= 32:
                raise ValueError("Invalid reaction")
            return Inbound(kind, room, message_id, "", user_id, actor_name, is_bot, actor_id, [], emoji)
        raw_content = obj.get("content")
        if not isinstance(raw_content, str):
            raise ValueError("Invalid message content")
        content = json.loads(raw_content)
        if not isinstance(content, dict) or not isinstance(content.get("message"), str):
            raise ValueError("Invalid nested content")
        files = file_parameters(content.get("parameters"))
        if kind == "Activity":
            # System messages: only file shares matter. Talk names them "file_shared",
            # "" (before Talk 23) or "message" (Talk 25, no caption); any Activity that
            # carries a file counts. Without files, Talk lost the file while rendering
            # the webhook; the helper looks it up.
            if obj.get("name") != "file_shared" and not files:
                note_ignored("system message", name=str(obj.get("name"))[:64], files=len(files))
                return None
        text = render(content["message"], content.get("parameters"))
        if not text and not files:
            note_ignored("empty message without files", type=kind, name=str(obj.get("name"))[:64],
                         parameters=len(content.get("parameters") or {}))
            return None
        return Inbound(kind, room, message_id, text, user_id, actor_name, is_bot, actor_id, files, None)


    async def _handle_webhook(self, request):
        # Reject duplicate security headers instead of selecting an arbitrary one.
        for header in ("X-Nextcloud-Talk-Random", "X-Nextcloud-Talk-Signature"):
            if len(request.headers.getall(header, [])) != 1:
                note_drop("missing or repeated signature headers")
                return web.Response(status=401)
        backends = request.headers.getall("X-Nextcloud-Talk-Backend", [])
        try:
            if len(backends) > 1 or (backends and origin(backends[0]) != origin(self._base_url)):
                note_drop("X-Nextcloud-Talk-Backend names another server")
                return web.Response(status=401)
        except ValueError:
            note_drop("unreadable X-Nextcloud-Talk-Backend")
            return web.Response(status=401)
        nonce = request.headers["X-Nextcloud-Talk-Random"]
        signature = request.headers["X-Nextcloud-Talk-Signature"]
        raw_body = await request.read()  # aiohttp's application size limit applies.
        if not self._verify_inbound(nonce, raw_body, signature):
            note_drop("bad signature")
            return web.Response(status=401)
        try:
            message = self._parse_message(raw_body)
        except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
            logger.warning("[nextcloud-talk] Signed webhook rejected as malformed (%s)", type(exc).__name__)
            return web.Response(status=400)
        # No replay-state reads/mutations until after authentication/schema checks.
        if self._seen_nonces.get(nonce):
            note_ignored("repeated nonce")
            return web.Response(status=200)
        if message is None:
            self._seen_nonces.put(nonce)
            return web.Response(status=200)
        room, mid, text, uid, name, is_bot, actor_id, files = message[1:9]
        if message.kind == "Like":
            self._seen_nonces.put(nonce)
            self._accept_reaction(room, mid, message.emoji, uid, name, actor_id)
            return web.Response(status=200)
        key = (room, mid)  # caches belong to exactly one adapter/bot identity
        # The helper account posts our outbound files; answering them would loop.
        if (self._seen_events.get(key) or (is_bot and self._ignore_bots)
                or actor_id == self._helper_actor):
            note_ignored("duplicate event" if self._seen_events.get(key) else
                         "helper account" if actor_id == self._helper_actor else "bot author",
                         type=message.kind, files=len(files))
            self._seen_nonces.put(nonce)
            self._seen_events.put(key)
            return web.Response(status=200)
        # Reserving is synchronous: concurrent delivery cannot pass while the
        # first request awaits metadata/admission. A pending request is NOT acked.
        if (nonce in self._pending_nonces or key in self._pending_events
                or len(self._pending_events) >= self.MAX_INFLIGHT):
            return web.Response(status=503, headers={"Retry-After": "1"})
        if files or message.kind == "Activity":
            if len(self._media_tasks) >= self.MAX_MEDIA_TASKS:
                return web.Response(status=503, headers={"Retry-After": "1"})
            self._seen_nonces.put(nonce)
            self._seen_events.put(key)
            if not text:  # before the task runs, so a text right behind it pairs
                self._hold_start((room, uid))
            task = asyncio.create_task(self._admit_media(room, mid, text, uid, name, is_bot, files))
            self._media_tasks.add(task)
            task.add_done_callback(self._media_tasks.discard)
            return web.Response(status=200)
        if (room, uid) in self._holds:
            source = await self._source(room, uid, name, is_bot)
            if self._hold_take_text((room, uid), mid, source, text):
                self._seen_nonces.put(nonce)
                self._seen_events.put(key)
                return web.Response(status=200)
        self._pending_nonces.add(nonce)
        self._pending_events.add(key)
        event = None
        try:
            source = await self._source(room, uid, name, is_bot)
            # Native admission refuses adapter metadata on this platform.
            event = MessageEvent(text=text, message_type=MessageType.TEXT,
                                 source=source, message_id=mid)
            await self.handle_message(event)
            # Modern SDK: explicit False is failed admission. Older handlers
            # lack the receipt (None): successful return retains legacy meaning.
            if getattr(event, "_gateway_accepted", None) is False:
                return web.Response(status=503, headers={"Retry-After": "1"})
            self._seen_nonces.put(nonce)
            self._seen_events.put(key)
            return web.Response(status=200)
        except asyncio.CancelledError:
            if event is not None and getattr(event, "_gateway_accepted", None) is True:
                self._seen_nonces.put(nonce)
                self._seen_events.put(key)
            raise
        except Exception:
            # Do not log payloads, URLs, signatures or exception strings.
            if event is not None and getattr(event, "_gateway_accepted", None) is True:
                self._seen_nonces.put(nonce)
                self._seen_events.put(key)
                return web.Response(status=200)
            logger.warning("[nextcloud-talk] Gateway admission failed")
            return web.Response(status=503, headers={"Retry-After": "1"})
        finally:
            self._pending_nonces.discard(nonce)
            self._pending_events.discard(key)

    async def _source(self, room, uid, name, is_bot):
        room_type = await self._get_room_type(room)
        return self.build_source(chat_id=room, chat_name=room, chat_type="dm" if room_type == 1 else "group",
                                 user_id=uid, user_name=name, is_bot=is_bot)

    async def _admit_media(self, room, mid, text, uid, name, is_bot, files):
        logger.info("[nextcloud-talk] File share received (%d file(s) in webhook)", len(files))
        # Without a caption the attachment waits for the next text (see pairing.py).
        # The hold itself was registered synchronously by the webhook handler.
        key, held, event, source = (room, uid), not text, None, None
        try:
            async with self._media_slots:
                if not files:
                    text, files = (await self._files.message_files(room, mid)) if self._files else ("", [])
                    if not files:
                        logger.warning("[nextcloud-talk] File share without a readable file; ignored")
                        return
                source = await self._source(room, uid, name, is_bot)
                captioned = await build_media_event(self, source, room, mid, text, files)
                if held and not text:
                    event = captioned
                    return
                await self.handle_message(captioned)
            if getattr(captioned, "_gateway_accepted", None) is False:
                logger.warning("[nextcloud-talk] Gateway refused a message with attachments")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("[nextcloud-talk] Message with attachments could not be admitted")
        finally:
            if held:
                self._hold_done(key, event, source, mid)

    async def _dispatch_inline_reply(self, event, **kwargs):
        # Current SDK's busy /new, /stop, /approve and clarify bypass paths
        # dispatch successfully but leave the admission receipt False. Keep ALL
        # command logic in the SDK and fill only that missing receipt.
        await super()._dispatch_inline_reply(event, **kwargs)
        event._gateway_accepted = True

    async def _read_json(self, response):
        data = bytearray()
        async for chunk in response.content.iter_chunked(65536):
            data.extend(chunk)
            if len(data) > self.MAX_BODY_BYTES:
                raise ValueError("OCS response too large")
        content_type = response.headers.get("Content-Type", "").lower()
        if "xml" in content_type:
            # NC 32 can return XML despite Accept: application/json. Reject
            # DTDs at the parser (also covers UTF-16), never expand entities.
            root = parse_xml(data)
            if root.tag != "ocs" or len(root.findall("meta")) != 1 or len(root.findall("data")) != 1:
                raise ValueError("Invalid OCS XML envelope")

            def fields(element):
                result = {}
                if element.text and element.text.strip():
                    raise ValueError("Invalid OCS XML data")
                for child in element:
                    if child.tag in result:
                        raise ValueError("Duplicate OCS XML field")
                    if child.tag in {"status", "statuscode", "id", "type"} and len(child):
                        raise ValueError("Invalid OCS XML scalar")
                    result[child.tag] = child.text
                return result

            meta = fields(root.find("meta"))
            ocs_data = fields(root.find("data"))
            # XML scalars are strings, unlike JSON room metadata.
            if "type" in ocs_data:
                if ocs_data["type"] not in {"1", "2", "3", "4", "5", "6"}:
                    raise ValueError("Invalid XML room type")
                ocs_data["type"] = int(ocs_data["type"])
            return {"ocs": {"meta": meta, "data": ocs_data}}
        return json.loads(data)

    async def _get_room_type(self, room):
        room = room_token(room)
        cached = self._room_type_cache.get(room)
        if cached is not None:
            return cached
        if not (self._api_user and self._api_pass and self._session and not self._session.closed):
            return 2
        # Serialize lookups so bursts do not defeat global credential-failure
        # backoff; a second room must not immediately repeat a 401/timeout.
        async with self._lookup_lock:
            cached = self._room_type_cache.get(room)
            if cached is not None:
                return cached
            if time.monotonic() < self._lookup_retry_at:
                return 2
            try:
                url = f"{self._base_url}/ocs/v2.php/apps/spreed/api/v4/room/{quote(room, safe='')}"
                async with self._session.get(url,
                        headers={"OCS-APIRequest": "true", "Accept": "application/json",
                                 "Authorization": encode_basic_auth(self._api_user, self._api_pass)},
                        timeout=self._lookup_timeout, allow_redirects=False) as response:
                    if response.status != 200:
                        raise ValueError("Room lookup refused")
                    room_type = ocs_data(await self._read_json(response)).get("type")
                    if type(room_type) is not int or room_type not in {1, 2, 3, 4, 5, 6}:
                        raise ValueError("Invalid room type")
                self._room_type_cache.put(room, room_type)
                self._lookup_failures = 0
                self._lookup_retry_at = 0.0
                return room_type
            except (ClientError, asyncio.TimeoutError, ValueError, UnicodeError, RecursionError):
                self._lookup_failures = min(self._lookup_failures + 1, 5)
                delay = min(self.LOOKUP_BACKOFF * 2 ** (self._lookup_failures - 1), self.LOOKUP_BACKOFF_MAX)
                self._lookup_retry_at = time.monotonic() + delay
                logger.warning("[nextcloud-talk] Room metadata unavailable; using group with backoff")
                return 2

    async def connect(self, *, is_reconnect: bool = False, **kwargs):
        async with self._lifecycle_lock:
            if self._running:
                return True
            try:
                parsed = urlsplit(self._base_url)
                valid = (parsed.scheme in {"http", "https"} and bool(parsed.hostname)
                         and (parsed.port is None or 1 <= parsed.port <= 65535))
            except ValueError:
                valid = False
            if (valid and parsed.scheme == "http" and self._api_user
                    and parsed.hostname not in {"127.0.0.1", "::1", "localhost"}):
                logger.error("[nextcloud-talk] Refusing to send account credentials over plain HTTP")
                return False
            if (not valid
                    or parsed.username or parsed.password or parsed.query or parsed.fragment
                    or not self._secret or not self._path.startswith("/")
                    or not 0 <= self._port <= 65535):
                logger.error("[nextcloud-talk] Invalid or missing connection settings")
                return False
            identity = hashlib.sha256(self._base_url.encode() + b"\0" + self._secret).hexdigest()
            if identity in _OWNERS and _OWNERS[identity] is not self:
                logger.error("[nextcloud-talk] Bot identity already owned in this process")
                return False
            try:
                if not self._acquire_platform_lock("nextcloud_talk_bot", identity, "Nextcloud Talk bot identity"):
                    return False
                self._owned_identity = identity
                _OWNERS[identity] = self
                connector = TCPConnector(limit=32, limit_per_host=16)
                try:
                    self._session = ClientSession(timeout=self._http_timeout, trust_env=False,
                                                  connector=connector)
                except BaseException:
                    await connector.close()
                    raise
                app = web.Application(client_max_size=self.MAX_BODY_BYTES)
                app.router.add_post(self._path, self._handle_webhook)
                self._runner = web.AppRunner(app, access_log=None, shutdown_timeout=10)
                await self._runner.setup()
                # Deliberately no SO_REUSEPORT: another owner must fail loudly.
                self._site = web.TCPSite(self._runner, self._host, self._port)
                await self._site.start()
                self._mark_connected()
                return True
            except asyncio.CancelledError:
                await self._cleanup()
                raise
            except Exception:
                logger.error("[nextcloud-talk] Connect failed; cleaning up resources")
                await self._cleanup()
                return False

    async def _cleanup(self):
        pending = [task for task in (*self._media_tasks, *self._prompt_tasks) if not task.done()]
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        self._holds.clear()
        runner, session = self._runner, self._session
        self._runner = self._site = self._session = None
        try:
            if runner:
                await runner.cleanup()
        finally:
            try:
                if session:
                    await session.close()
            finally:
                if self._owned_identity:
                    _OWNERS.pop(self._owned_identity, None)
                    self._release_platform_lock()
                    self._owned_identity = None
                self._mark_disconnected()

    async def disconnect(self):
        async with self._lifecycle_lock:
            await self._cleanup()

    def _send_retry_is_final(self, result):
        # The base SDK otherwise retries based on error text OR sends a plain
        # fallback even with retryable=False. OCS has no idempotency key here.
        return True

    @staticmethod
    def _failure(error, state="unknown", status=None):
        return SendResult(success=False, error=error, retryable=False,
                          raw_response={"delivery_state": state, "http_status": status})

    async def send(self, chat_id, content, reply_to=None, metadata=None):
        if not self._session or self._session.closed:
            return self._failure("Nextcloud Talk adapter is disconnected", "not_sent")
        try:
            room = room_token(chat_id)
            if not isinstance(content, str) or not content.strip() or len(content) > 32000:
                raise ValueError("Invalid message text")
            # Talk's bot endpoint answers 201 without the new message's id; the
            # reference id lets the helper find it (cards need it for reactions).
            reference = secrets.token_hex(32)
            body = {"message": content, "referenceId": reference}
            if reply_to is not None:
                body["replyTo"] = positive_id(reply_to)
            nonce = self._make_random()
            signature = self._sign_outbound(nonce, content)
        except (ValueError, UnicodeError):
            return self._failure("Invalid Nextcloud Talk outbound message", "not_sent")
        headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "OCS-APIRequest": "true", "X-Nextcloud-Talk-Bot-Random": nonce,
                   "X-Nextcloud-Talk-Bot-Signature": signature}
        url = f"{self._base_url}/ocs/v2.php/apps/spreed/api/v1/bot/{quote(room, safe='')}/message"
        try:
            async with self._session.post(url, json=body, headers=headers, allow_redirects=False) as response:
                if response.status not in {200, 201}:
                    state = "rejected" if 400 <= response.status < 500 else "unknown"
                    return self._failure(f"Nextcloud Talk HTTP {response.status}", state, response.status)
                try:
                    payload = await self._read_json(response)
                    ocs_d = ocs_data(payload)
                    # An explicit empty acknowledgement has no ID. Never invent
                    # one, nor accept malformed nonempty data as an empty ack.
                    message_id = positive_id(ocs_d.get("id")) if ocs_d else None
                except (ValueError, UnicodeError, RecursionError):
                    return self._failure("Nextcloud Talk delivery unconfirmed: invalid OCS acknowledgement",
                                         status=response.status)
                return SendResult(success=True, message_id=message_id,
                                  raw_response={"delivery_state": "confirmed", "http_status": response.status,
                                                "reference_id": reference})
        except asyncio.TimeoutError:
            return self._failure("Nextcloud Talk delivery unconfirmed: request timed out")
        except ClientError:
            return self._failure("Nextcloud Talk delivery unconfirmed: transport error")

    async def get_chat_info(self, chat_id):
        room_type = await self._get_room_type(chat_id)
        return {"name": chat_id, "type": "dm" if room_type == 1 else "group"}
