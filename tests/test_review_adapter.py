"""Webhook admission: shutdown, room lookups and captionless-attachment holds."""
from harness import *  # noqa: F401,F403  (installs the sandbox first)
from harness import Harness

from test_media import PNG, file_param, share_payload


class ReviewAdapterTests(Harness):
    async def helper(self, **extra):
        return await self.connected(api_user="helper", api_password="helper-pw", **extra)

    def place(self, room, mid, path, data):
        self.dav[path] = data
        self.context[(room, mid)] = [{"id": int(mid), "messageParameters": {
            "file": dict(file_param(data=data), path=path)}}]

    async def drain(self, adapter):
        while adapter._media_tasks:
            await asyncio.gather(*list(adapter._media_tasks), return_exceptions=True)

    # -- M3: shutdown with a hold in flight ------------------------------------------
    async def test_disconnect_with_text_waiting_on_a_download_admits_nothing(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.dav_delay = 30
        self.place("test-room", "900", "Talk/cat.png", PNG)
        await self.post(adapter, share_payload([file_param()], name="message"))
        await self.post(adapter, payload(text="look", mid="901"), nonce="t" * 64)
        await asyncio.sleep(0.05)
        self.assertTrue(adapter._holds)
        await asyncio.wait_for(adapter.disconnect(), 3)
        await asyncio.sleep(0.1)
        handoff.assert_not_awaited()
        self.assertFalse(adapter._media_tasks)

    # -- M4: a room the helper cannot see is not a global outage --------------------
    async def test_missing_room_does_not_back_off_other_rooms(self):
        for status in (404, 403):
            with self.subTest(status=status):
                adapter = await self.connected(api_user="offline-user", api_password="offline-password")
                self.lookups = 0
                self.lookup_status = status
                self.assertEqual(await adapter._get_room_type("room-one"), 2)
                self.lookup_status = 200
                self.assertEqual(await adapter._get_room_type("room-two"), 1)
                self.assertEqual(await adapter._get_room_type("room-one"), 2)  # remembered briefly
                self.assertEqual(self.lookups, 2)
                self.assertEqual(adapter._lookup_failures, 0)

    async def test_unauthorized_and_server_errors_still_back_off(self):
        adapter = await self.connected(api_user="offline-user", api_password="offline-password")
        self.lookup_status = 503
        self.assertEqual(await adapter._get_room_type("room-one"), 2)
        self.assertEqual(await adapter._get_room_type("room-two"), 2)
        self.assertEqual(self.lookups, 1)

    # -- L3: refused held attachment is reported ------------------------------------
    async def test_refused_held_attachment_is_logged(self):
        adapter = await self.helper()
        self.admit(adapter, accepted=False)
        self.place("test-room", "900", "Talk/cat.png", PNG)
        with self.assertLogs(mod.logger.name.rsplit(".", 1)[0], "WARNING") as logs:
            await self.post(adapter, share_payload([file_param()], name="message"))
            await self.drain(adapter)
        self.assertIn("Gateway refused a held attachment", "\n".join(logs.output))

    # -- L4: duplicate text delivery while the hold waits ---------------------------
    async def test_duplicate_text_during_room_lookup_is_paired_once(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.lookup_delay = 0.2
        self.dav_delay = 0.4
        self.place("test-room", "900", "Talk/cat.png", PNG)
        await self.post(adapter, share_payload([file_param()], name="message"))
        await asyncio.sleep(0.02)
        statuses = await asyncio.gather(self.post(adapter, payload(text="look", mid="901"), nonce="t" * 64),
                                        self.post(adapter, payload(text="look", mid="901"), nonce="u" * 64))
        await self.drain(adapter)
        self.assertEqual(handoff.await_count, 1)
        self.assertEqual(handoff.await_args.args[0].text, "look")
        self.assertIn(200, [s.status for s in statuses])
        # Talk retries the refused one; it is now a known duplicate.
        self.assertEqual((await self.post(adapter, payload(text="look", mid="901"), nonce="v" * 64)).status, 200)
        await self.drain(adapter)
        self.assertEqual(handoff.await_count, 1)
