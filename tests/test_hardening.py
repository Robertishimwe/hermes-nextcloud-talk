"""Offline regressions for the webhook transport, inherited from 0.2.1 and Phase 1."""
from harness import *  # noqa: F401,F403  (installs the sandbox first)
from harness import Harness


class OfflineTests(Harness):
    async def test_signature_before_cache_and_bad_signature_replay(self):
        adapter = self.make()
        handoff = self.admit(adapter)
        self.assertEqual((await self.post(adapter, signature="0" * 64)).status, 401)
        self.assertEqual(len(adapter._seen_nonces.entries), 0)
        self.assertEqual(len(adapter._seen_events.entries), 0)
        self.assertEqual((await self.post(adapter)).status, 200)
        self.assertEqual(handoff.await_count, 1)
        self.assertEqual((await self.post(adapter, signature="0" * 64)).status, 401)

    async def test_random_is_not_assumed_hex_or_fixed_64(self):
        adapter = self.make()
        handoff = self.admit(adapter)
        for index, nonce in enumerate(["Z+/=\\_-" * 9, "G" * 32, "Q" * 256]):
            req = Request(payload(mid=str(index + 1)), nonce)
            req.headers["X-Nextcloud-Talk-Signature"] = req.headers["X-Nextcloud-Talk-Signature"].upper()
            self.assertEqual((await adapter._handle_webhook(req)).status, 200)
        self.assertEqual(handoff.await_count, 3)

    async def test_malformed_headers_are_controlled(self):
        adapter = self.make()
        for nonce in ["", "x" * 31, "x" * 257, "é" * 64, "x" * 63 + "\n", "x" * 63 + " "]:
            with self.subTest(nonce_length=len(nonce)):
                self.assertEqual((await self.post(adapter, nonce=nonce)).status, 401)
        for sig in ["g" * 64, "é" * 64, "x", "0" * 65]:
            self.assertEqual((await self.post(adapter, signature=sig)).status, 401)
        for header in ("X-Nextcloud-Talk-Random", "X-Nextcloud-Talk-Signature"):
            req = Request(payload())
            req.headers.add(header, req.headers[header])
            self.assertEqual((await adapter._handle_webhook(req)).status, 401)
            del req.headers[header]
            self.assertEqual((await adapter._handle_webhook(req)).status, 401)
        self.assertFalse(adapter._seen_nonces.entries)

    async def test_malformed_json_and_nested_shapes(self):
        adapter = self.make()
        handoff = self.admit(adapter)
        malformed = [[], None, "text", 12, {}, {"type": []}]
        for key in ("actor", "object", "target"):
            for bad in (None, [], "text", 3):
                p = payload()
                p[key] = bad
                malformed.append(p)
        for field, bad_values in (("id", [None, [], 1]), ("name", [None, {}]), ("type", [[]])):
            for bad in bad_values:
                p = payload()
                p["actor"][field] = bad
                malformed.append(p)
        for bad in (None, {}, [], 3, "not json", "[]", "null", '{"message": 5}', '{"message": null}'):
            p = payload()
            p["object"]["content"] = bad
            malformed.append(p)
        for bad in (None, True, 0, -1, [], "unknown", ""):
            p = payload()
            p["object"]["id"] = bad
            malformed.append(p)
        for bad in (None, [], "../room", "", "room?query"):
            p = payload()
            p["target"]["id"] = bad
            malformed.append(p)
        for p in malformed:
            with self.subTest(shape=type(p).__name__):
                self.assertEqual((await adapter._handle_webhook(Request(p))).status, 400)
        for raw in (b"{", b"\xff", b'{"type":'):
            self.assertEqual((await self.post(adapter, raw=raw)).status, 400)
        self.assertFalse(adapter._seen_nonces.entries)
        handoff.assert_not_awaited()
        self.assertEqual((await self.post(adapter)).status, 200)

    async def test_ignored_event_types_and_empty_text(self):
        adapter = self.make()
        handoff = self.admit(adapter)
        for value in ({"type": "Join"}, {"type": "Leave"}, {"type": "Undo"}, payload(text="  ")):
            self.assertEqual((await self.post(adapter, value)).status, 200)
        # Reactions are handled now, so a reaction without actor or target is malformed.
        self.assertEqual((await self.post(adapter, {"type": "Like"}, nonce="l" * 64)).status, 400)
        handoff.assert_not_awaited()

    async def test_duplicate_nonce_and_room_message_dedupe(self):
        adapter = self.make()
        handoff = self.admit(adapter)
        for nonce in (NONCE, NONCE, "b" * 64):
            self.assertEqual((await self.post(adapter, nonce=nonce)).status, 200)
        self.assertEqual(handoff.await_count, 1)
        self.assertEqual((await self.post(adapter, payload(room="other-room"), nonce="c" * 64)).status, 200)
        self.assertEqual((await self.post(adapter, payload(mid="124"), nonce="d" * 64)).status, 200)
        self.assertEqual(handoff.await_count, 3)

    async def test_cache_count_bound_and_expiration(self):
        cache = mod._TTLCache(2, 10)
        with patch.object(mod.time, "monotonic", return_value=100):
            for key in ("a", "b", "c"):
                cache.put(key)
            self.assertEqual(list(cache.entries), ["b", "c"])
            self.assertIsNone(cache.get("a"))
        with patch.object(mod.time, "monotonic", return_value=111):
            self.assertIsNone(cache.get("b"))
            self.assertFalse(cache.entries)
        adapter = self.make()
        adapter._seen_nonces = mod._TTLCache(2, 300)
        adapter._seen_events = mod._TTLCache(2, 3600)
        self.admit(adapter)
        for i in range(8):
            await self.post(adapter, payload(mid=str(i + 1)), nonce=str(i) * 64)
        self.assertEqual(len(adapter._seen_nonces.entries), 2)
        self.assertEqual(len(adapter._seen_events.entries), 2)

    async def test_bot_ignored_by_default_human_reports_work(self):
        adapter = self.make()
        handoff = self.admit(adapter)
        for index, (actor, kind) in enumerate((("bots/reporter", "Person"), ("users/service", "Application"),
                                              ("users/automation", "Service"))):
            self.assertEqual((await self.post(adapter, payload(actor, mid=str(index + 1), actor_type=kind),
                                             nonce=str(index) * 64)).status, 200)
        handoff.assert_not_awaited()
        await self.post(adapter, payload(text="Daily report from a human"), nonce="h" * 64)
        event = handoff.await_args.args[0]
        self.assertFalse(event.source.is_bot)
        self.assertEqual(event.source.user_id, "human")
        self.assertEqual(event.source.chat_type, "group")
        self.assertTrue(event.allow_gateway_control)

    async def test_bot_opt_in_metadata_and_guest_identity(self):
        adapter = self.make(ignore_bots=False)
        handoff = self.admit(adapter)
        await self.post(adapter, payload("bots/reporter"))
        event = handoff.await_args.args[0]
        self.assertTrue(event.source.is_bot)
        self.assertEqual(event.source.user_id, "bots/reporter")
        self.assertEqual(event.source.user_id, "bots/reporter")
        await self.post(adapter, payload("guests/users/guest", mid="124"), nonce="g" * 64)
        event = handoff.await_args.args[0]
        self.assertFalse(event.source.is_bot)
        self.assertEqual(event.source.user_id, "guests/users/guest")

    async def test_events_pass_native_admission_metadata_check(self):
        from gateway.session_envelope import _native_metadata
        adapter = self.make(ignore_bots=False)
        handoff = self.admit(adapter)
        for index, actor in enumerate(("users/human", "bots/reporter", "guests/abc")):
            await self.post(adapter, payload(actor, mid=str(200 + index)), nonce=str(index) * 64)
            self.assertIsNotNone(_native_metadata(handoff.await_args.args[0]), actor)

    async def test_stale_or_future_published_events_are_dropped(self):
        from datetime import datetime, timedelta, timezone
        adapter = self.make()
        handoff = self.admit(adapter)
        now = datetime.now(timezone.utc)
        cases = [(now - timedelta(minutes=11), False), (now + timedelta(minutes=3), False),
                 (now - timedelta(minutes=9), True), (now + timedelta(seconds=90), True)]
        for index, (when, admitted) in enumerate(cases):
            p = payload(mid=str(300 + index))
            p["published"] = when.isoformat(timespec="seconds")
            before = handoff.await_count
            self.assertEqual((await self.post(adapter, p, nonce=str(index) * 64)).status, 200)
            self.assertEqual(handoff.await_count - before, int(admitted), when)

    async def test_dropped_webhooks_say_why_once_a_minute(self):
        from datetime import datetime, timedelta, timezone
        adapter = self.make()
        mod._drop_logged.clear()
        stale = payload(mid="320")
        stale["published"] = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="seconds")
        with self.assertLogs(mod.logger, "WARNING") as logs:
            await self.post(adapter, stale, nonce="s" * 64)
            await self.post(adapter, payload(mid="321"), nonce="t" * 64, signature="0" * 64)
            await self.post(adapter, payload(mid="322"), nonce="u" * 64, signature="0" * 64)
        self.assertEqual(len(logs.output), 2, logs.output)
        self.assertIn("timestamp outside", logs.output[0])
        self.assertIn("bad signature", logs.output[1])

    async def test_malformed_published_is_rejected(self):
        adapter = self.make()
        handoff = self.admit(adapter)
        for index, bad in enumerate(("yesterday", 12, [], "2026-13-40T00:00:00+00:00", "2026-01-01T00:00:00")):
            p = payload(mid=str(400 + index))
            p["published"] = bad
            self.assertEqual((await self.post(adapter, p, nonce=str(index) * 64)).status, 400, bad)
        handoff.assert_not_awaited()

    async def test_backend_header_must_match_configured_server(self):
        adapter = self.make(base_url="https://cloud.example.com")
        handoff = self.admit(adapter)
        cases = [("https://evil.example.com/", 401), ("http://cloud.example.com/", 401),
                 ("https://cloud.example.com:8443/", 401), ("https://cloud.example.com/", 200),
                 ("https://CLOUD.example.com", 200)]
        for index, (backend, status) in enumerate(cases):
            req = Request(payload(mid=str(500 + index)), str(index) * 64)
            req.headers["X-Nextcloud-Talk-Backend"] = backend
            self.assertEqual((await adapter._handle_webhook(req)).status, status, backend)
        self.assertEqual(handoff.await_count, 2)
        req = Request(payload(mid="510"), "d" * 64)
        req.headers.add("X-Nextcloud-Talk-Backend", "https://cloud.example.com/")
        req.headers.add("X-Nextcloud-Talk-Backend", "https://cloud.example.com/")
        self.assertEqual((await adapter._handle_webhook(req)).status, 401)

    async def test_plain_http_with_account_credentials_refuses_to_connect(self):
        adapter = self.make(base_url="http://cloud.example.com", api_user="helper", api_password="pw")
        self.assertFalse(await adapter.connect())
        for url in ("https://cloud.example.com", "http://127.0.0.1:1", "http://localhost:1"):
            adapter = self.make(base_url=url, api_user="helper", api_password="pw")
            self.assertTrue(await adapter.connect(), url)
            await adapter.disconnect()
        adapter = self.make(base_url="http://cloud.example.com")
        self.assertTrue(await adapter.connect())

    async def test_helper_account_messages_are_never_admitted(self):
        adapter = self.make(api_user="hermes-files", api_password="pw")
        handoff = self.admit(adapter)
        self.assertEqual((await self.post(adapter, payload("users/hermes-files", mid="600"))).status, 200)
        handoff.assert_not_awaited()
        await self.post(adapter, payload("users/hermes-files-2", mid="601"), nonce="e" * 64)
        self.assertEqual(handoff.await_count, 1)

    async def test_every_ignored_webhook_says_why_without_content(self):
        adapter = self.make()
        handoff = self.admit(adapter)
        system = payload(text="secret words")
        system["type"], system["object"]["name"] = "Activity", "call_started"
        empty = payload(text="", mid="801")
        other = payload(mid="802")
        other["type"] = "Delete"
        bot = payload("bots/other", mid="803", actor_type="Application")
        with self.assertLogs(mod.logger, "INFO") as logs:
            for i, value in enumerate((system, empty, other, bot)):
                self.assertEqual((await self.post(adapter, value, nonce=str(i) * 64)).status, 200)
            await self.post(adapter, bot, nonce="3" * 64)
        text = "\n".join(logs.output)
        for reason in ("system message", "'call_started'", "empty message without files",
                       "event type not handled", "bot author", "repeated nonce"):
            self.assertIn(reason, text)
        self.assertNotIn("secret words", text)
        self.assertNotIn("test-room", text)
        handoff.assert_not_awaited()

    async def test_logs_never_contain_secrets_or_message_bodies(self):
        import logging
        records = []
        handler = logging.Handler(logging.INFO)
        handler.emit = lambda record: records.append(record.getMessage() + repr(record.args) + str(record.exc_info))
        root = logging.getLogger()
        root.addHandler(handler)
        try:
            body = "very private message body"
            adapter = await self.connected(api_user="helper", api_password="helper-app-password")
            self.admit(adapter, accepted=False)
            await self.post(adapter, payload(text=body))
            await self.post(adapter, payload(text=body), signature="0" * 64)
            adapter.handle_message = AsyncMock(side_effect=RuntimeError(body))
            await self.post(adapter, payload(text=body, mid="700"), nonce="f" * 64)
            self.lookup_status = 401
            adapter._room_type_cache.entries.clear()
            await adapter._get_room_type("other-room")
            for status in (500, 404):
                self.response_status = status
                await adapter.send("test-room", body)
            self.response_status, self.response_raw = 201, b"not json " + body.encode()
            await adapter.send("test-room", body)
            bad = self.make(base_url="http://cloud.example.com", api_user="helper", api_password="helper-app-password")
            await bad.connect()
        finally:
            root.removeHandler(handler)
        self.assertTrue(records)
        text = "\n".join(records)
        for secret in (SECRET, "helper-app-password", body, NONCE, "f" * 64):
            self.assertNotIn(secret, text)

    async def test_admission_false_allows_same_nonce_retry(self):
        adapter = self.make()
        handoff = self.admit(adapter, False)
        self.assertEqual((await self.post(adapter)).status, 503)
        self.assertFalse(adapter._seen_events.entries)
        self.assertFalse(adapter._seen_nonces.entries)
        self.assertFalse(adapter._pending_events)
        self.admit(adapter)
        self.assertEqual((await self.post(adapter)).status, 200)
        self.assertEqual(handoff.await_count, 1)

    async def test_admission_exception_allows_new_nonce_retry(self):
        adapter = self.make()
        adapter.handle_message = AsyncMock(side_effect=RuntimeError("fixture"))
        self.assertEqual((await self.post(adapter)).status, 503)
        handoff = self.admit(adapter)
        self.assertEqual((await self.post(adapter, nonce="r" * 64)).status, 200)
        self.assertEqual(handoff.await_count, 1)

    async def test_legacy_none_receipt_and_none_return_are_distinct(self):
        adapter = self.make()
        handoff = self.admit(adapter, None)
        self.assertEqual((await self.post(adapter)).status, 200)
        self.assertEqual((await self.post(adapter, nonce="l" * 64)).status, 200)
        self.assertEqual(handoff.await_count, 1)
        other = self.make()
        other.handle_message = AsyncMock(return_value=None)  # modern event still False
        self.assertEqual((await self.post(other)).status, 503)

    async def test_real_sdk_no_handler_is_retryable(self):
        adapter = self.make()
        self.assertEqual((await self.post(adapter)).status, 503)
        self.assertFalse(adapter._seen_events.entries)

    async def test_real_sdk_command_path_and_busy_bypass_receipt(self):
        adapter = self.make()
        adapter._message_handler = AsyncMock(return_value=None)
        captured = []
        def start(event, key):
            captured.append(event)
            return True
        with patch.object(adapter, "_start_session_processing", side_effect=start):
            self.assertEqual((await self.post(adapter, payload(text="/help"))).status, 200)
        self.assertTrue(captured[0].is_command())
        self.assertEqual(captured[0].get_command(), "help")
        key = adapter._event_session_key(captured[0])
        # Keep a real active guard owned by a task so SDK self-healing does not
        # clear it. /approve must use the inline path, NOT model processing.
        guard_task = asyncio.create_task(asyncio.Event().wait())
        adapter._active_sessions[key] = asyncio.Event()
        adapter._session_tasks[key] = guard_task
        try:
            self.assertEqual((await self.post(adapter, payload(mid="124", text="/approve"), nonce="a" * 64)).status, 200)
            self.assertEqual((await self.post(adapter, payload(mid="124", text="/approve"), nonce="b" * 64)).status, 200)
            adapter._message_handler.assert_awaited_once()
            self.assertEqual(adapter._message_handler.await_args.args[0].get_command(), "approve")
        finally:
            guard_task.cancel()
            await asyncio.gather(guard_task, return_exceptions=True)
            adapter._session_tasks.clear()
            adapter._active_sessions.clear()

    async def test_concurrent_duplicate_not_acked_before_admission(self):
        adapter = self.make()
        entered, release = asyncio.Event(), asyncio.Event()
        async def delayed(event):
            entered.set()
            await release.wait()
            event._gateway_accepted = False
        adapter.handle_message = AsyncMock(side_effect=delayed)
        first = asyncio.create_task(self.post(adapter))
        await entered.wait()
        self.assertEqual((await self.post(adapter)).status, 503)
        self.assertEqual((await self.post(adapter, nonce="q" * 64)).status, 503)
        self.assertEqual(adapter.handle_message.await_count, 1)
        release.set()
        self.assertEqual((await first).status, 503)
        self.admit(adapter)
        self.assertEqual((await self.post(adapter)).status, 200)

    async def test_inflight_bound_and_cancellation_release(self):
        adapter = self.make()
        adapter.MAX_INFLIGHT = 1
        entered = asyncio.Event()
        async def wait_forever(event):
            entered.set()
            await asyncio.Event().wait()
        adapter.handle_message = AsyncMock(side_effect=wait_forever)
        first = asyncio.create_task(self.post(adapter))
        await entered.wait()
        self.assertEqual((await self.post(adapter, payload(mid="124"), nonce="q" * 64)).status, 503)
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        self.assertFalse(adapter._pending_events)
        self.assertFalse(adapter._pending_nonces)
        self.admit(adapter)
        self.assertEqual((await self.post(adapter)).status, 200)

    async def test_exception_after_receipt_does_not_redeliver(self):
        adapter = self.make()
        async def accepted_then_error(event):
            event._gateway_accepted = True
            raise RuntimeError("post-admission fixture")
        adapter.handle_message = AsyncMock(side_effect=accepted_then_error)
        self.assertEqual((await self.post(adapter)).status, 200)
        self.assertEqual((await self.post(adapter, nonce="z" * 64)).status, 200)
        self.assertEqual(adapter.handle_message.await_count, 1)

    async def test_real_http_webhook_and_body_limit(self):
        adapter = await self.connected()
        handoff = self.admit(adapter)
        port = adapter._site._server.sockets[0].getsockname()[1]
        url = f"http://127.0.0.1:{port}{adapter._path}"
        req = Request(payload())
        async with ClientSession(timeout=ClientTimeout(total=3)) as client:
            async with client.post(url, data=req.body, headers=req.headers) as response:
                self.assertEqual(response.status, 200)
            async with client.post(url, data=b"x", headers={}) as response:
                self.assertEqual(response.status, 401)
            async with client.post(url, data=io.BytesIO(b"x" * (adapter.MAX_BODY_BYTES + 1)), headers=req.headers) as response:
                self.assertEqual(response.status, 413)
        self.assertEqual(handoff.await_count, 1)

    async def test_outbound_valid_ocs_signing_and_reply(self):
        adapter = await self.connected()
        session = adapter._session
        for code in (100, 200, 201, "200"):
            self.response_body = ocs({"id": "789"}, code=code)
            result = await adapter.send("test-room", "hello ü\nworld", reply_to="123")
            self.assertTrue(result.success)
            self.assertEqual(result.message_id, "789")
            self.assertEqual(result.raw_response["delivery_state"], "confirmed")
        self.assertIs(adapter._session, session)
        body = dict(self.received[0][1])
        self.assertRegex(body.pop("referenceId"), r"^[0-9a-f]{64}$")
        self.assertEqual(body, {"message": "hello ü\nworld", "replyTo": "123"})
        self.assertNotEqual(self.received[0][1]["referenceId"], self.received[1][1]["referenceId"])

    async def test_outbound_http_errors_no_sdk_retry_or_body_leak(self):
        adapter = await self.connected()
        self.response_raw = b"server private body must not escape"
        for status in (400, 401, 403, 404, 413, 429, 500, 502):
            with self.subTest(status=status):
                before = len(self.received)
                self.response_status = status
                result = await adapter._send_with_retry("test-room", "hello", base_delay=0)
                self.assertFalse(result.success)
                self.assertIsNone(result.message_id)
                self.assertFalse(result.retryable)
                self.assertNotIn("private", result.error)
                self.assertEqual(len(self.received), before + 1)
                self.assertEqual(result.raw_response["delivery_state"], "rejected" if status < 500 else "unknown")

    async def test_outbound_malformed_success_and_ocs_errors_no_retry(self):
        adapter = await self.connected()
        bodies = [None, [], {}, {"ocs": []}, {"ocs": {"data": {"id": 1}}},
                  ocs(code=997, status="error"), ocs(code=200, status="failure"),
                  ocs(code=True), ocs({"unexpected": "value"}),
                  {"ocs": {"meta": {"status": "ok", "statuscode": 200}}}]
        for bad_id in (None, True, {}, [], 0, -1, 1.5, "unknown", ""):
            bodies.append(ocs({"id": bad_id}))
        for body in bodies:
            before = len(self.received)
            self.response_body = body
            result = await adapter._send_with_retry("test-room", "hello", base_delay=0)
            self.assertFalse(result.success)
            self.assertIsNone(result.message_id)
            self.assertEqual(result.raw_response["delivery_state"], "unknown")
            self.assertEqual(len(self.received), before + 1)
        for raw in (b"not JSON", b"\xff", b"x" * (adapter.MAX_BODY_BYTES + 1)):
            self.response_raw = raw
            result = await adapter._send_with_retry("test-room", "hello", base_delay=0)
            self.assertFalse(result.success)

    async def test_reconnect_keyword_contract_and_resource_lifecycle(self):
        parameter = inspect.signature(mod.NextcloudTalkAdapter.connect).parameters["is_reconnect"]
        self.assertEqual(parameter.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(parameter.default, False)
        adapter = self.make()
        self.assertTrue(await adapter.connect(is_reconnect=False))
        session, site = adapter._session, adapter._site
        self.assertTrue(await adapter.connect(is_reconnect=True))
        self.assertIs(adapter._session, session)
        self.assertIs(adapter._site, site)
        await adapter.disconnect()
        self.assertTrue(session.closed)
        self.assertTrue(await adapter.connect(is_reconnect=True))
        self.assertIsNot(adapter._session, session)
        self.assertTrue(adapter._running)

    async def test_nc32_xml_success_with_and_without_message_id(self):
        adapter = await self.connected()
        for media_type in ("application/xml; charset=utf-8", "text/xml", "Application/XML"):
            for data, expected_id in (("<data><id>789</id></data>", "789"), ("<data/>", None)):
                with self.subTest(media_type=media_type, data=data):
                    self.response_headers = {"Content-Type": media_type}
                    self.response_raw = ("<?xml version='1.0'?><ocs><meta><status>ok</status>"
                                         "<statuscode>200</statuscode></meta>" + data + "</ocs>").encode()
                    before = len(self.received)
                    result = await adapter._send_with_retry("test-room", "hello", base_delay=0)
                    self.assertTrue(result.success)
                    self.assertEqual(result.message_id, expected_id)
                    self.assertEqual(result.raw_response["delivery_state"], "confirmed")
                    self.assertEqual(len(self.received), before + 1)

    async def test_empty_json_ocs_ack_has_no_synthetic_id(self):
        adapter = await self.connected()
        for empty in ({}, [], None):
            self.response_body = ocs()
            self.response_body["ocs"]["data"] = empty
            result = await adapter.send("test-room", "hello")
            self.assertTrue(result.success)
            self.assertIsNone(result.message_id)

    async def test_xml_errors_malformed_and_entities_never_retry(self):
        adapter = await self.connected()
        self.response_headers = {"Content-Type": "application/xml"}
        good_meta = "<meta><status>ok</status><statuscode>200</statuscode></meta>"
        cases = [b"<ocs>", b"not xml", b"\xff", b"<ocs><data/></ocs>",
                 b"<ocs><meta><status>error</status><statuscode>997</statuscode></meta><data/></ocs>"]
        cases += [(f"<ocs>{good_meta}{data}</ocs>").encode() for data in
                  ("", "<data><id/></data>", "<data><id>0</id></data>",
                   "<data><id>unknown</id></data>", "<data><id><nested>1</nested></id></data>",
                   "<data><id>1</id><id>2</id></data>", "<data/><data/>")]
        cases += [(f"<wrong>{good_meta}<data><id>1</id></data></wrong>").encode(),
                  (f"<ocs>{good_meta}{good_meta}<data/></ocs>").encode()]
        dtd = ("<!DOCTYPE ocs [<!ENTITY fixture '789'>]>"
               f"<ocs>{good_meta}<data><id>&fixture;</id></data></ocs>")
        cases += [dtd.encode(), dtd.encode("utf-16"), b"x" * (adapter.MAX_BODY_BYTES + 1)]
        for raw in cases:
            with self.subTest(size=len(raw)):
                self.response_raw = raw
                before = len(self.received)
                result = await adapter._send_with_retry("test-room", "hello", base_delay=0)
                self.assertFalse(result.success)
                self.assertIsNone(result.message_id)
                self.assertFalse(result.retryable)
                self.assertEqual(len(self.received), before + 1)

    async def test_xml_room_metadata_and_malformed_backoff(self):
        adapter = await self.connected(api_user="offline-user", api_password="offline-password")
        self.lookup_raw = (b"<ocs><meta><status>ok</status><statuscode>200</statuscode></meta>"
                           b"<data><type>1</type></data></ocs>")
        self.assertEqual(await adapter._get_room_type("room-one"), 1)
        self.lookup_raw = b"<ocs>"
        self.assertEqual(await adapter._get_room_type("room-two"), 2)
        self.assertEqual(await adapter._get_room_type("room-three"), 2)
        self.assertEqual(self.lookups, 2)

    async def test_outbound_redirect_not_followed(self):
        adapter = await self.connected()
        self.response_status = 307
        self.response_headers = {"Location": "/redirect-target"}
        result = await adapter._send_with_retry("test-room", "hello", base_delay=0)
        self.assertFalse(result.success)
        self.assertEqual(result.raw_response["http_status"], 307)
        self.assertEqual(len(self.received), 1)

    async def test_outbound_timeout_is_unknown_no_blind_retry(self):
        adapter = self.make(base_url=await self.server())
        adapter._http_timeout = ClientTimeout(total=0.03, connect=0.02, sock_read=0.02)
        self.assertTrue(await adapter.connect())
        self.response_delay = 0.08
        result = await adapter._send_with_retry("test-room", "hello", base_delay=0)
        self.assertFalse(result.success)
        self.assertFalse(result.retryable)
        self.assertEqual(result.raw_response["delivery_state"], "unknown")
        self.assertEqual(len(self.received), 1)

    async def test_outbound_connection_failure_and_disconnected_send(self):
        url = await self.server()
        await self.servers[-1].close()
        adapter = self.make(base_url=url)
        result = await adapter.send("test-room", "hello")
        self.assertEqual(result.raw_response["delivery_state"], "not_sent")
        self.assertTrue(await adapter.connect())
        # Refused connection to the just-closed fake server, never a production
        # endpoint. Transport errors conservatively remain unconfirmed.
        result = await adapter._send_with_retry("test-room", "hello", base_delay=0)
        self.assertFalse(result.success)
        self.assertEqual(result.raw_response["delivery_state"], "unknown")

    async def test_invalid_outbound_input_never_posts(self):
        adapter = await self.connected()
        for room, text, reply in (("../bad", "hello", None), ("test-room", "", None),
                                  ("test-room", "x" * 32001, None), ("test-room", [], None),
                                  ("test-room", "hello", True)):
            result = await adapter.send(room, text, reply_to=reply)
            self.assertEqual(result.raw_response["delivery_state"], "not_sent")
        self.assertFalse(self.received)

    async def test_room_metadata_success_cache_and_dm(self):
        adapter = await self.connected(api_user="offline-user", api_password="offline-password")
        handoff = self.admit(adapter)
        await self.post(adapter)
        self.assertEqual(handoff.await_args.args[0].source.chat_type, "dm")
        self.assertEqual((await adapter.get_chat_info("test-room"))["type"], "dm")
        self.assertEqual(self.lookups, 1)
        value, _ = adapter._room_type_cache.entries["test-room"]
        adapter._room_type_cache.entries["test-room"] = (value, 0)
        await adapter.get_chat_info("test-room")
        self.assertEqual(self.lookups, 2)

    async def test_room_lookup_failure_global_backoff_recovery(self):
        adapter = await self.connected(api_user="offline-user", api_password="offline-password")
        self.lookup_status = 401
        self.assertEqual(await adapter._get_room_type("room-one"), 2)
        self.assertEqual(await adapter._get_room_type("room-two"), 2)
        self.assertEqual(self.lookups, 1)
        self.assertEqual(adapter._lookup_failures, 1)
        adapter._lookup_retry_at = 0
        self.assertEqual(await adapter._get_room_type("room-one"), 2)
        self.assertEqual(adapter._lookup_failures, 2)
        self.lookup_status = 200
        adapter._lookup_retry_at = 0
        self.assertEqual(await adapter._get_room_type("room-one"), 1)
        self.assertEqual(adapter._lookup_failures, 0)
        self.assertEqual(self.lookups, 3)

    async def test_room_lookup_malformed_and_timeout_backoff(self):
        adapter = await self.connected(api_user="offline-user", api_password="offline-password")
        self.lookup_body = ocs({"type": True})
        self.assertEqual(await adapter._get_room_type("room-one"), 2)
        self.lookup_body = ocs({"type": 1})
        adapter._lookup_retry_at = 0
        adapter._lookup_timeout = ClientTimeout(total=0.03, sock_read=0.02)
        self.lookup_delay = 0.08
        self.assertEqual(await adapter._get_room_type("room-one"), 2)
        self.assertEqual(await adapter._get_room_type("room-two"), 2)
        self.assertEqual(self.lookups, 2)

    async def test_room_lookup_optional_and_singleflight(self):
        adapter = await self.connected()
        self.assertEqual(await adapter._get_room_type("room-one"), 2)
        self.assertEqual(self.lookups, 0)
        adapter._files = mod.HelperFiles(adapter, "offline-user", "offline-password",
                                         upload_folder="", max_bytes=1)
        self.lookup_delay = 0.02
        self.assertEqual(await asyncio.gather(*(adapter._get_room_type("room-one") for _ in range(5))), [1] * 5)
        self.assertEqual(self.lookups, 1)

    async def test_session_lifecycle_timeouts_and_reconnect(self):
        adapter = self.make()
        self.assertIsNone(adapter._session)
        self.assertTrue(await adapter.connect())
        session, runner = adapter._session, adapter._runner
        self.assertEqual(session.timeout.total, 20)
        self.assertEqual(session.timeout.connect, 5)
        self.assertEqual(session.timeout.sock_read, 15)
        self.assertTrue(await adapter.connect())
        self.assertIs(adapter._session, session)
        self.assertIs(adapter._runner, runner)
        await adapter.disconnect()
        self.assertTrue(session.closed)
        self.assertIsNone(adapter._session)
        self.assertIsNone(adapter._runner)
        self.assertIsNone(adapter._site)
        self.assertFalse(adapter._running)
        await adapter.disconnect()
        self.assertTrue(await adapter.connect())
        self.assertIsNot(adapter._session, session)

    async def test_identity_lock_same_process_and_no_reuse_port(self):
        one = self.make()
        self.assertTrue(await one.connect())
        duplicate = self.make()
        self.assertFalse(await duplicate.connect())
        self.assertIsNone(duplicate._session)
        # Different identity, same listener port: must fail bind, not load-share.
        port = one._site._server.sockets[0].getsockname()[1]
        two = self.make(bot_secret="different-offline-fixture", webhook_port=port)
        self.assertFalse(await two.connect())
        self.assertIsNone(two._session)
        self.assertIsNone(two._runner)
        self.assertIsNone(two._owned_identity)
        await one.disconnect()
        self.assertTrue(await duplicate.connect())

    async def test_connect_failure_cleanup_and_cancellation(self):
        adapter = self.make()
        sessions = []
        real_session = mod.ClientSession
        def capture_session(*args, **kwargs):
            session = real_session(*args, **kwargs)
            sessions.append(session)
            return session
        with patch.object(mod, "ClientSession", side_effect=capture_session), \
             patch.object(mod.web.TCPSite, "start", side_effect=RuntimeError("fixture")):
            self.assertFalse(await adapter.connect())
        self.assertTrue(sessions[-1].closed)
        self.assertIsNone(adapter._runner)
        self.assertIsNone(adapter._owned_identity)
        with patch.object(mod, "ClientSession", side_effect=capture_session), \
             patch.object(mod.web.TCPSite, "start", side_effect=asyncio.CancelledError):
            with self.assertRaises(asyncio.CancelledError):
                await adapter.connect()
        self.assertTrue(sessions[-1].closed)
        self.assertIsNone(adapter._owned_identity)
        self.assertTrue(await adapter.connect())

    async def test_connect_lock_denial_creates_no_session(self):
        adapter = self.make()
        with patch.object(adapter, "_acquire_platform_lock", return_value=False), \
             patch.object(mod, "ClientSession") as factory:
            self.assertFalse(await adapter.connect())
            factory.assert_not_called()
        self.assertIsNone(adapter._owned_identity)

    async def test_disconnect_runner_error_still_closes_session(self):
        adapter = self.make()
        self.assertTrue(await adapter.connect())
        session = adapter._session
        real_cleanup = adapter._runner.cleanup
        async def cleanup_error():
            await real_cleanup()
            raise RuntimeError("fixture")
        with patch.object(mod.web.AppRunner, "cleanup", side_effect=cleanup_error):
            with self.assertRaises(RuntimeError):
                await adapter.disconnect()
        self.assertTrue(session.closed)
        self.assertIsNone(adapter._owned_identity)
        self.assertFalse(adapter._running)

    async def test_scoped_secrets_env_precedence_and_unrelated_secret_ignored(self):
        with patch.dict(os.environ, {"NC_TALK_BOT_SECRET": "process-fixture",
                                     "NC_TALK_BASE_URL": "http://127.0.0.1:2",
                                     "NC_TALK_BOT_SECRET_OTHER_PROFILE": SECRET,
                                     "NC_TALK_IGNORE_BOTS": "false"}):
            adapter = self.make()
            self.assertEqual(adapter._secret, b"process-fixture")
            self.assertFalse(adapter._ignore_bots)
            self.assertFalse(adapter._verify_inbound(NONCE, Request(payload()).body,
                                                     Request(payload()).headers["X-Nextcloud-Talk-Signature"]))
            with patch.object(secret_scope, "_MULTIPLEX_ACTIVE", True):
                token = secret_scope.set_secret_scope({"NC_TALK_BOT_SECRET": "scoped-fixture",
                                                       "NC_TALK_BASE_URL": "http://127.0.0.1:3"})
                try:
                    scoped = self.make()
                    self.assertEqual(scoped._secret, b"scoped-fixture")
                    self.assertEqual(scoped._base_url, "http://127.0.0.1:3")
                    self.assertTrue(scoped._ignore_bots)  # no process-env bleed
                    self.assertTrue(plugin.check_requirements())
                    self.assertEqual(plugin._env_enablement()["bot_secret"], "scoped-fixture")
                finally:
                    secret_scope.reset_secret_scope(token)
                token = secret_scope.set_secret_scope({})
                try:
                    self.assertTrue(plugin.check_requirements())  # dependencies, not credentials
                    self.assertFalse(plugin.validate_config(PlatformConfig(extra={})))
                    self.assertIsNone(plugin._env_enablement())
                    self.assertEqual(self.make()._secret, SECRET.encode())  # own YAML
                finally:
                    secret_scope.reset_secret_scope(token)

    async def test_config_only_real_sdk_factory(self):
        self.assertTrue(plugin.check_requirements())
        self.assertIsNone(plugin._env_enablement())
        config = PlatformConfig(extra={"base_url": "http://127.0.0.1:1", "bot_secret": SECRET,
                                       "webhook_host": "127.0.0.1", "webhook_port": 0})
        adapter = platform_registry.create_adapter("nextcloud_talk", config)
        self.assertIsInstance(adapter, mod.NextcloudTalkAdapter)
        self.adapters.append(adapter)
        self.assertTrue(await adapter.connect())
        self.assertIsNone(platform_registry.create_adapter("nextcloud_talk", PlatformConfig(extra={})))

    async def test_bad_url_connect_is_controlled(self):
        for url in ("http://[broken", "http://127.0.0.1:bad", "ftp://127.0.0.1", "", "http://user:password@127.0.0.1"):
            adapter = self.make(base_url=url)
            self.assertFalse(await adapter.connect())
            self.assertIsNone(adapter._session)
            self.assertIsNone(adapter._owned_identity)

    async def test_client_session_constructor_failure_cleans_connector(self):
        adapter = self.make()
        connectors = []
        real_connector = mod.TCPConnector
        def capture_connector(*args, **kwargs):
            connector = real_connector(*args, **kwargs)
            connectors.append(connector)
            return connector
        with patch.object(mod, "TCPConnector", side_effect=capture_connector), \
             patch.object(mod, "ClientSession", side_effect=RuntimeError("fixture")):
            self.assertFalse(await adapter.connect())
        self.assertTrue(connectors[0].closed)
        self.assertIsNone(adapter._owned_identity)

    async def test_registration_seeding_and_boolean_validation(self):
        class Context:
            def register_platform(inner, **kwargs):
                inner.values = kwargs
        ctx = Context()
        plugin.register(ctx)
        self.assertIs(ctx.values["adapter_factory"], mod.NextcloudTalkAdapter)
        self.assertEqual(ctx.values["name"], "nextcloud_talk")
        # A per-platform allowlist, like the built-in adapters have
        self.assertEqual(ctx.values["allowed_users_env"], "NC_TALK_ALLOWED_USERS")
        self.assertEqual(ctx.values["allow_all_env"], "NC_TALK_ALLOW_ALL_USERS")
        with patch.dict(os.environ, {"NC_TALK_BASE_URL": "http://127.0.0.1:3",
                                     "NC_TALK_BOT_SECRET": SECRET,
                                     "NC_TALK_WEBHOOK_PORT": "12345", "NC_TALK_HOME_ROOM": "home-room",
                                     "NC_TALK_IGNORE_BOTS": "false"}):
            seed = plugin._env_enablement()
            self.assertEqual(seed["webhook_port"], "12345")
            self.assertEqual(seed["home_channel"]["chat_id"], "home-room")
            self.assertEqual(seed["ignore_bots"], "false")
            self.assertTrue(plugin.validate_config(PlatformConfig(extra={})))
        for value in ("false", "0", False):
            self.assertFalse(self.make(ignore_bots=value)._ignore_bots)
        for value in ("true", "1", True):
            self.assertTrue(self.make(ignore_bots=value)._ignore_bots)
        with self.assertRaises(ValueError):
            self.make(ignore_bots="maybe")


if __name__ == "__main__":
    run()
