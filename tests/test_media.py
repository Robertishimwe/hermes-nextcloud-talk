"""Attachments: Talk file shares in, helper-account uploads out."""
from harness import *  # noqa: F401,F403  (installs the sandbox first)
from harness import Harness
import shutil
import struct
import subprocess
import tempfile
import time
import zlib
from gateway.session_envelope import _media_clause, _native_metadata
from nc_hardening.pairing import NO_MESSAGE_NOTE


def png_bytes():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))


PNG = png_bytes()


def file_param(file_id="42", name="cat.png", mimetype="image/png", size=None, data=PNG):
    return {"type": "file", "id": file_id, "name": name, "mimetype": mimetype,
            "size": str(len(data) if size is None else size), "path": name, "link": "https://x/f/" + file_id}


def share_payload(files, message="{file}", mid="900", room="test-room", actor="users/human",
                  name="file_shared", kind="Activity"):
    params = {"actor": {"type": "user", "id": actor.split("/", 1)[1], "name": "Test Person"}}
    for index, item in enumerate(files):
        params["file" if index == 0 else f"file{index}"] = item
    return {"type": kind, "actor": {"id": actor, "name": "Test Person", "type": "Person"},
            "target": {"id": room},
            "object": {"type": "Note", "id": mid, "name": name,
                       "content": json.dumps({"message": message, "parameters": params})}}


class MediaTests(Harness):
    async def helper(self, **extra):
        return await self.connected(api_user="helper", api_password="helper-pw", **extra)

    def place(self, room, mid, path, data, file_id="42", **meta):
        """Put a file in the helper's tree and make the chat context point at it."""
        self.dav[path] = data
        param = dict(file_param(file_id=file_id, data=data, **meta), path=path)
        self.context[(room, mid)] = [{"id": int(mid), "messageParameters": {"file": param}}]

    async def drain(self, adapter):
        while adapter._media_tasks:
            await asyncio.gather(*list(adapter._media_tasks), return_exceptions=True)

    async def deliver(self, adapter, value, nonce=NONCE):
        response = await self.post(adapter, value, nonce=nonce)
        await self.drain(adapter)
        return response

    # -- inbound -------------------------------------------------------------
    async def test_image_share_is_acknowledged_before_download_and_admitted_as_photo(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/cat.png", PNG)
        self.dav_delay = 0.5
        started = time.monotonic()
        response = await self.post(adapter, share_payload([file_param()]))
        self.assertEqual(response.status, 200)
        self.assertLess(time.monotonic() - started, 0.3)
        handoff.assert_not_awaited()
        await self.drain(adapter)
        event = handoff.await_args.args[0]
        self.assertEqual(event.message_type, MessageType.PHOTO)
        self.assertEqual(event.media_types, ["image/png"])
        self.assertEqual(Path(event.media_urls[0]).read_bytes(), PNG)
        self.assertEqual(event.text, NO_MESSAGE_NOTE)
        self.assertIsNotNone(_native_metadata(event))
        self.assertEqual(event.source.user_id, "human")

    async def test_caption_is_kept_as_text(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/cat.png", PNG)
        await self.deliver(adapter, share_payload([file_param()], message="what breed is this?"))
        event = handoff.await_args.args[0]
        self.assertEqual(event.text, "what breed is this?")
        self.assertEqual(len(event.media_urls), 1)

    async def test_small_text_file_is_inlined(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        data = b"line one\nline two\n"
        self.place("test-room", "900", "Talk/notes.txt", data, name="notes.txt", mimetype="text/plain")
        await self.deliver(adapter, share_payload([file_param(name="notes.txt", mimetype="text/plain", data=data)]))
        event = handoff.await_args.args[0]
        self.assertEqual(event.message_type, MessageType.DOCUMENT)
        self.assertIn("[Content of notes.txt]:\nline one\nline two", event.text)
        self.assertEqual(event.media_text_inlined, [True])
        self.assertIsNone(_media_clause(event))

    async def test_pdf_is_delivered_as_document_path_without_inlining(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        data = b"%PDF-1.4\n%fake\n"
        self.place("test-room", "900", "Talk/report.pdf", data, name="report.pdf", mimetype="application/pdf")
        await self.deliver(adapter, share_payload([file_param(name="report.pdf", mimetype="application/pdf", data=data)]))
        event = handoff.await_args.args[0]
        self.assertEqual(event.message_type, MessageType.DOCUMENT)
        self.assertEqual(event.media_types, ["application/pdf"])
        self.assertEqual(event.media_filenames, ["report.pdf"])
        self.assertEqual(event.media_text_inlined, [False])
        self.assertNotIn("%PDF", event.text)

    async def test_talk_voice_recording_becomes_voice_message(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        data = b"OggS" + b"\x00" * 60
        name = "Talk recording from 2026-12-20 10-00-00 (hermes).ogg"
        self.place("test-room", "900", "Talk/" + name, data, name=name, mimetype="audio/ogg")
        await self.deliver(adapter, share_payload([file_param(name=name, mimetype="audio/ogg", data=data)]))
        event = handoff.await_args.args[0]
        self.assertEqual(event.message_type, MessageType.VOICE)
        self.assertTrue(event.media_types[0].startswith("audio/"))

    async def test_oversized_attachment_is_not_downloaded(self):
        adapter = await self.helper(max_attachment_mb=1)
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/big.bin", b"x")
        await self.deliver(adapter, share_payload([file_param(name="big.bin", size=2 * 1024 * 1024)]))
        event = handoff.await_args.args[0]
        self.assertEqual(event.media_urls, [])
        self.assertIn("big.bin", event.text)
        self.assertIn("1 MB", event.text)
        self.assertFalse([r for r in self.dav_requests if r[0] == "GET"])

    async def test_body_larger_than_announced_is_cut_off(self):
        adapter = await self.helper(max_attachment_mb=1)
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/lie.bin", b"x" * (1024 * 1024 + 10), mimetype="application/octet-stream")
        await self.deliver(adapter, share_payload([file_param(name="lie.bin", mimetype="application/octet-stream", size=10)]))
        event = handoff.await_args.args[0]
        self.assertEqual(event.media_urls, [])
        self.assertIn("lie.bin", event.text)

    async def test_chunked_body_without_length_is_capped(self):
        adapter = await self.helper(max_attachment_mb=1)
        handoff = self.admit(adapter)
        self.dav_chunked = True
        self.place("test-room", "900", "Talk/lie.bin", b"x" * (1024 * 1024 + 10), mimetype="application/octet-stream")
        await self.deliver(adapter, share_payload([file_param(name="lie.bin", mimetype="application/octet-stream", size=10)]))
        self.assertEqual(handoff.await_args.args[0].media_urls, [])
        self.place("test-room", "901", "Talk/ok.png", PNG)
        await self.deliver(adapter, share_payload([file_param()], mid="901"), nonce="c" * 64)
        self.assertEqual(Path(handoff.await_args.args[0].media_urls[0]).read_bytes(), PNG)

    async def test_without_helper_account_the_agent_is_told_why(self):
        adapter = await self.connected()
        handoff = self.admit(adapter)
        await self.deliver(adapter, share_payload([file_param()], message="see this"))
        event = handoff.await_args.args[0]
        self.assertEqual(event.media_urls, [])
        self.assertTrue(event.text.startswith("see this"))
        self.assertIn("helper account", event.text)

    async def test_search_fallback_when_chat_context_is_unavailable(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.dav["Shared/cat.png"] = PNG
        self.search_hrefs = ["/remote.php/dav/files/helper/Shared/cat.png"]
        await self.deliver(adapter, share_payload([file_param()]))
        event = handoff.await_args.args[0]
        self.assertEqual(Path(event.media_urls[0]).read_bytes(), PNG)
        query = next(r[2] for r in self.dav_requests if r[0] == "SEARCH")
        self.assertIn(b"<d:literal>42</d:literal>", query)
        self.assertIn(b"/files/helper", query)

    async def test_context_with_other_file_id_is_not_trusted(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/other.png", PNG, file_id="43")
        await self.deliver(adapter, share_payload([file_param(file_id="42")]))
        event = handoff.await_args.args[0]
        self.assertEqual(event.media_urls, [])
        self.assertFalse([r for r in self.dav_requests if r[0] == "GET"])

    async def test_unsafe_paths_are_never_requested(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        for index, path in enumerate(("../../admin/files/secret.txt", "Talk/../../x", "/", "a/\x00b")):
            mid = str(910 + index)
            self.context[("test-room", mid)] = [{"id": int(mid), "messageParameters": {
                "file": dict(file_param(), path=path)}}]
            await self.deliver(adapter, share_payload([file_param()], mid=mid), nonce=str(index) * 64)
            self.assertEqual(handoff.await_args.args[0].media_urls, [], path)
        self.search_hrefs = ["/remote.php/dav/files/admin/secret.txt", "/remote.php/dav/files/helper/../admin/x"]
        await self.deliver(adapter, share_payload([file_param()], mid="920"), nonce="s" * 64)
        self.assertEqual(handoff.await_args.args[0].media_urls, [])
        self.assertFalse([r for r in self.dav_requests if r[0] == "GET"])

    async def test_several_files_in_one_message(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.dav["Talk/a.png"] = PNG
        self.dav["Talk/b.txt"] = b"bee"
        a = dict(file_param(file_id="1", name="a.png"), path="Talk/a.png")
        b = dict(file_param(file_id="2", name="b.txt", mimetype="text/plain", data=b"bee"), path="Talk/b.txt")
        self.context[("test-room", "900")] = [{"id": 900, "messageParameters": {"file": a, "file1": b}}]
        await self.deliver(adapter, share_payload([file_param(file_id="1", name="a.png"),
                                                   file_param(file_id="2", name="b.txt", mimetype="text/plain", data=b"bee")]))
        event = handoff.await_args.args[0]
        self.assertEqual(len(event.media_urls), 2)
        self.assertEqual(event.message_type, MessageType.PHOTO)
        self.assertIsNone(_media_clause(event))

    async def test_helper_account_shares_are_ignored(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/cat.png", PNG)
        self.assertEqual((await self.deliver(adapter, share_payload([file_param()], actor="users/helper"))).status, 200)
        handoff.assert_not_awaited()
        self.assertFalse(self.dav_requests)

    async def test_other_system_messages_are_ignored(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        for index, name in enumerate(("user_added", "call_started", "message_deleted")):
            p = share_payload([], message="{actor} did something", name=name, mid=str(930 + index))
            self.assertEqual((await self.deliver(adapter, p, nonce=str(index) * 64)).status, 200)
        p = share_payload([], message="no file here", name="file_shared", mid="940")
        self.assertEqual((await self.deliver(adapter, p, nonce="z" * 64)).status, 200)
        handoff.assert_not_awaited()

    async def test_file_lost_in_webhook_is_recovered_through_the_helper(self):
        # Talk renders the webhook without a viewer and can drop the file, leaving
        # "{actor} shared a file which is no longer available" plus the caption.
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.dav["Talk/cat.png"] = PNG
        self.context[("test-room", "900")] = [{"id": 900, "message": "what is this?", "messageParameters": {
            "actor": {"type": "user", "id": "human", "name": "Test Person"},
            "file": dict(file_param(), path="Talk/cat.png")}}]
        lost = share_payload([], message="*{actor} shared a file which is no longer available*\n\nwhat is this?")
        self.assertEqual((await self.deliver(adapter, lost)).status, 200)
        event = handoff.await_args.args[0]
        self.assertEqual(event.text, "what is this?")
        self.assertEqual(event.message_type, MessageType.PHOTO)
        self.assertEqual(Path(event.media_urls[0]).read_bytes(), PNG)

    async def test_file_share_nobody_can_read_is_dropped(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        lost = share_payload([], message="*{actor} shared a file which is no longer available*")
        self.assertEqual((await self.deliver(adapter, lost)).status, 200)
        handoff.assert_not_awaited()
        plain = await self.connected()
        handoff = self.admit(plain)
        await self.deliver(plain, lost, nonce="q" * 64)
        handoff.assert_not_awaited()

    async def test_legacy_empty_name_with_file_is_accepted(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/cat.png", PNG)
        await self.deliver(adapter, share_payload([file_param()], name=""))
        self.assertEqual(len(handoff.await_args.args[0].media_urls), 1)

    async def test_invalid_file_parameters_are_rejected(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        bad = [dict(file_param(), id="abc"), dict(file_param(), id="0"), dict(file_param(), size="-1"),
               dict(file_param(), name=7), dict(file_param(), mimetype=None)]
        for index, item in enumerate(bad):
            response = await self.deliver(adapter, share_payload([item], mid=str(950 + index)), nonce=str(index) * 64)
            self.assertEqual(response.status, 400, item)
        many = [file_param(file_id=str(i + 1)) for i in range(11)]
        self.assertEqual((await self.deliver(adapter, share_payload(many, mid="960"), nonce="m" * 64)).status, 400)
        handoff.assert_not_awaited()

    async def test_redelivery_of_a_share_is_admitted_once(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/cat.png", PNG)
        await self.deliver(adapter, share_payload([file_param()]))
        await self.deliver(adapter, share_payload([file_param()]), nonce="r" * 64)
        self.assertEqual(handoff.await_count, 1)

    async def test_pending_media_work_is_bounded(self):
        adapter = await self.helper()
        self.admit(adapter)
        self.dav_delay = 5
        adapter.MAX_MEDIA_TASKS = 2
        statuses = []
        for index in range(3):
            self.place("test-room", str(970 + index), "Talk/cat.png", PNG)
            response = await self.post(adapter, share_payload([file_param()], mid=str(970 + index)),
                                       nonce=str(index) * 64)
            statuses.append(response.status)
        self.assertEqual(statuses, [200, 200, 503])

    async def test_disconnect_cancels_pending_downloads(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.dav_delay = 30
        self.place("test-room", "900", "Talk/cat.png", PNG)
        await self.post(adapter, share_payload([file_param()]))
        await asyncio.sleep(0.05)
        self.assertTrue(adapter._media_tasks)
        await asyncio.wait_for(adapter.disconnect(), 3)
        self.assertFalse(adapter._media_tasks)
        handoff.assert_not_awaited()

    async def test_mentions_are_rendered_in_text_messages(self):
        adapter = self.make()
        handoff = self.admit(adapter)
        p = payload(text="hi {mention-user1} and {mention-call1}")
        p["object"]["content"] = json.dumps({"message": "hi {mention-user1} and {mention-call1}", "parameters": {
            "mention-user1": {"type": "user", "id": "ada", "name": "Ada Lovelace"},
            "mention-call1": {"type": "call", "id": "room", "name": "Everyone"}}})
        await self.post(adapter, p)
        self.assertEqual(handoff.await_args.args[0].text, "hi @Ada Lovelace and @Everyone")

    async def test_download_and_lookup_failures_become_notes(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        # The chat context points at a file the server then refuses to serve.
        self.context[("test-room", "900")] = [{"id": 900, "messageParameters": {
            "file": dict(file_param(), path="Talk/gone.png")}}]
        await self.deliver(adapter, share_payload([file_param()]))
        self.assertIn("could not be downloaded", handoff.await_args.args[0].text)
        # No context, and the search answers with an error or with broken XML.
        for index, status in enumerate((500, 207)):
            self.search_status = status
            self.search_hrefs = ["<broken"] if status == 207 else []
            await self.deliver(adapter, share_payload([file_param()], mid=str(980 + index)), nonce=str(index) * 64)
            self.assertIn("could not be downloaded", handoff.await_args.args[0].text)

    async def test_unreadable_image_is_reported(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/fake.png", b"not an image at all")
        await self.deliver(adapter, share_payload([file_param(data=b"not an image at all")]))
        event = handoff.await_args.args[0]
        self.assertEqual(event.media_urls, [])
        self.assertIn("could not be read", event.text)

    # -- outbound ------------------------------------------------------------
    def local_file(self, name, data):
        path = Path(SANDBOX.name) / name
        path.write_bytes(data)
        return str(path)

    async def test_captionless_share_named_message_is_admitted(self):
        # Talk 25 sends a captionless phone upload as an Activity named "message".
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/cat.png", PNG)
        self.assertEqual((await self.deliver(adapter, share_payload([file_param()], name="message"))).status, 200)
        self.assertEqual(handoff.await_args.args[0].message_type, MessageType.PHOTO)

    # -- pairing a captionless attachment with the next text -------------------
    async def test_text_after_captionless_image_becomes_one_message(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        adapter.PAIR_WINDOW = 5
        self.place("test-room", "900", "Talk/cat.png", PNG)
        await self.post(adapter, share_payload([file_param()], name="message"))
        await asyncio.sleep(0.2)
        handoff.assert_not_awaited()
        response = await self.post(adapter, payload(text="is this my cat?", mid="901"), nonce="t" * 64)
        self.assertEqual(response.status, 200)
        await self.drain(adapter)
        self.assertEqual(handoff.await_count, 1)
        event = handoff.await_args.args[0]
        self.assertEqual(event.text, "is this my cat?")
        self.assertEqual(event.message_type, MessageType.PHOTO)
        self.assertEqual(event.message_id, "901")
        self.assertEqual(Path(event.media_urls[0]).read_bytes(), PNG)

    async def test_text_during_download_waits_for_the_image(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.place("test-room", "900", "Talk/cat.png", PNG)
        self.dav_delay = 0.3
        await self.post(adapter, share_payload([file_param()], name="message"))
        await self.post(adapter, payload(text="look", mid="901"), nonce="t" * 64)
        handoff.assert_not_awaited()
        await self.drain(adapter)
        self.assertEqual(handoff.await_count, 1)
        self.assertEqual(handoff.await_args.args[0].text, "look")
        self.assertEqual(len(handoff.await_args.args[0].media_urls), 1)

    async def test_several_captionless_images_share_one_message(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        a = dict(file_param(file_id="1", name="a.png"), path="Talk/a.png")
        b = dict(file_param(file_id="2", name="b.png"), path="Talk/b.png")
        self.dav["Talk/a.png"] = self.dav["Talk/b.png"] = PNG
        self.context[("test-room", "900")] = [{"id": 900, "messageParameters": {"file": a}}]
        self.context[("test-room", "910")] = [{"id": 910, "messageParameters": {"file": b}}]
        await self.post(adapter, share_payload([a], name="message"))
        await self.post(adapter, share_payload([b], name="message", mid="910"), nonce="b" * 64)
        await self.drain(adapter)
        self.assertEqual(handoff.await_count, 1)
        event = handoff.await_args.args[0]
        self.assertEqual(len(event.media_urls), 2)
        self.assertEqual(event.text, NO_MESSAGE_NOTE)

    async def test_other_people_and_commands_do_not_pair(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        adapter.PAIR_WINDOW = 5
        self.place("test-room", "900", "Talk/cat.png", PNG)
        await self.post(adapter, share_payload([file_param()], name="message"))
        await asyncio.sleep(0.2)
        await self.post(adapter, payload("users/someone", text="hi", mid="901"), nonce="s" * 64)
        self.assertEqual(handoff.await_args.args[0].text, "hi")
        await self.post(adapter, payload(text="/stop", mid="902"), nonce="c" * 64)
        await self.drain(adapter)
        texts = [call.args[0].text for call in handoff.await_args_list]
        self.assertCountEqual(texts, ["hi", "/stop", NO_MESSAGE_NOTE])

    async def test_failed_captionless_download_still_delivers_the_text(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.context[("test-room", "900")] = [{"id": 900, "messageParameters": {
            "file": dict(file_param(), path="Talk/missing.png")}}]
        self.dav_delay = 0.2
        await self.post(adapter, share_payload([dict(file_param(), path="Talk/missing.png")], name="message"))
        await self.post(adapter, payload(text="what about this", mid="901"), nonce="t" * 64)
        await self.drain(adapter)
        self.assertEqual(handoff.await_count, 1)
        event = handoff.await_args.args[0]
        self.assertEqual(event.message_id, "901")
        self.assertIn("could not be downloaded", event.text)
        self.assertTrue(event.text.endswith("what about this"))
        self.assertEqual(event.media_urls, [])

    async def test_oversized_captionless_file_says_so_and_asks(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        await self.deliver(adapter, share_payload([file_param(name="big.bin", size=2 * 1024 ** 3)], name="message"))
        self.assertEqual(handoff.await_count, 1)
        text = handoff.await_args.args[0].text
        self.assertIn("larger than", text)
        self.assertTrue(text.endswith(NO_MESSAGE_NOTE))

    async def test_failed_admission_of_a_held_image_is_logged_not_raised(self):
        adapter = await self.helper()
        adapter.handle_message = AsyncMock(side_effect=RuntimeError("boom"))
        self.place("test-room", "900", "Talk/cat.png", PNG)
        with self.assertLogs(mod.logger.name.rsplit(".", 1)[0], "WARNING") as logs:
            await self.deliver(adapter, share_payload([file_param()], name="message"))
        self.assertIn("could not be admitted", "\n".join(logs.output))

    async def test_captioned_image_is_not_held(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        adapter.PAIR_WINDOW = 5
        self.place("test-room", "900", "Talk/cat.png", PNG)
        await self.deliver(adapter, share_payload([file_param()], message="{file} my cat"))
        self.assertEqual(handoff.await_count, 1)
        self.assertNotIn(NO_MESSAGE_NOTE, handoff.await_args.args[0].text)

    async def test_image_file_is_uploaded_and_shared_with_caption(self):
        adapter = await self.helper()
        path = self.local_file("chart.png", PNG)
        result = await adapter.send_image_file("test-room", path, caption="Here is the chart", reply_to="12")
        self.assertTrue(result.success, result.error)
        share = self.shares[-1]
        self.assertEqual(share["shareType"], "10")
        self.assertEqual(share["shareWith"], "test-room")
        self.assertTrue(share["path"].startswith("/Talk/Hermes/"))
        self.assertTrue(share["path"].endswith("-chart.png"))
        self.assertEqual(json.loads(share["talkMetaData"]), {"caption": "Here is the chart", "replyTo": 12})
        self.assertEqual(self.dav[share["path"].lstrip("/")], PNG)
        self.assertEqual(self.received, [])  # nothing through the bot endpoint

    async def test_mp3_voice_is_shared_as_voice_message(self):
        adapter = await self.helper()
        result = await adapter.send_voice("test-room", self.local_file("reply.mp3", b"ID3" + b"\0" * 40))
        self.assertTrue(result.success, result.error)
        self.assertEqual(json.loads(self.shares[-1]["talkMetaData"]), {"messageType": "voice-message"})
        self.assertTrue(self.shares[-1]["path"].endswith("-reply.mp3"))

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    async def test_ogg_voice_is_converted_to_mp3_because_talk_drops_other_types(self):
        adapter = await self.helper()
        ogg = Path(SANDBOX.name) / "tts.ogg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=0.3",
                        "-c:a", "libopus", str(ogg)], check=True)
        result = await adapter.send_voice("test-room", str(ogg))
        self.assertTrue(result.success, result.error)
        share = self.shares[-1]
        self.assertEqual(json.loads(share["talkMetaData"]), {"messageType": "voice-message"})
        self.assertTrue(share["path"].endswith("-tts.mp3"))
        self.assertEqual(self.dav[share["path"].lstrip("/")][:3] in (b"ID3", b"\xff\xfb", b"\xff\xf3"), True)
        self.assertEqual(list(Path(tempfile.gettempdir()).glob("nctalk-voice-*")), [])

    async def test_voice_without_ffmpeg_or_unconvertible_goes_out_as_audio(self):
        adapter = await self.helper()
        with patch("shutil.which", return_value=None):
            result = await adapter.send_voice("test-room", self.local_file("a.ogg", b"OggS" + b"\0" * 40))
        self.assertTrue(result.success, result.error)
        self.assertNotIn("talkMetaData", self.shares[-1])
        if shutil.which("ffmpeg"):
            with self.assertLogs(mod.logger.name.rsplit(".", 1)[0], "WARNING"):
                result = await adapter.send_voice("test-room", self.local_file("b.ogg", b"not audio"))
            self.assertTrue(result.success, result.error)
            self.assertNotIn("talkMetaData", self.shares[-1])
            self.assertTrue(self.shares[-1]["path"].endswith("-b.ogg"))

    async def test_document_uses_given_name_and_video_works(self):
        adapter = await self.helper()
        result = await adapter.send_document("test-room", self.local_file("tmp123", b"data"), file_name="report.csv")
        self.assertTrue(result.success, result.error)
        self.assertTrue(self.shares[-1]["path"].endswith("-report.csv"))
        self.assertNotIn("talkMetaData", self.shares[-1])
        result = await adapter.send_video("test-room", self.local_file("clip.mp4", b"\0\0\0\x18ftypmp42"))
        self.assertTrue(result.success, result.error)

    async def test_upload_folder_is_created_once(self):
        adapter = await self.helper()
        self.mkcol_status = 405  # already exists
        for name in ("a.png", "b.png"):
            self.assertTrue((await adapter.send_image_file("test-room", self.local_file(name, PNG))).success)
        mkcols = [r[1] for r in self.dav_requests if r[0] == "MKCOL"]
        self.assertEqual(mkcols, ["/remote.php/dav/files/helper/Talk", "/remote.php/dav/files/helper/Talk/Hermes"])

    async def test_failed_upload_falls_back_to_notice(self):
        adapter = await self.helper()
        self.put_status = 507
        result = await adapter.send_document("test-room", self.local_file("x.txt", b"x"), file_name="x.txt")
        self.assertFalse(self.shares)
        self.assertEqual(len(self.received), 1)  # friendly notice through the bot
        self.assertNotIn(SANDBOX.name, self.received[0][1]["message"])
        self.assertTrue(result.success)

    async def test_refused_share_removes_the_upload(self):
        adapter = await self.helper()
        self.share_status, self.share_body = 404, ocs([], code=404, status="failure")
        await adapter.send_image_file("test-room", self.local_file("c.png", PNG))
        self.assertTrue(any(r[0] == "DELETE" for r in self.dav_requests))
        self.assertFalse([p for p in self.dav if p.startswith("Talk/Hermes/")])

    async def test_unconfirmed_share_is_not_retried_or_deleted(self):
        adapter = await self.helper()
        self.share_status, self.share_raw = 200, b"{broken"
        result = await adapter.send_image_file("test-room", self.local_file("d.png", PNG))
        self.assertFalse(result.success)
        self.assertEqual(result.raw_response.get("delivery_state"), "unknown")
        self.assertEqual(len(self.shares), 1)
        self.assertFalse(any(r[0] == "DELETE" for r in self.dav_requests))
        self.assertEqual(self.received, [])

    async def test_folder_or_file_problems_fall_back_to_notice(self):
        adapter = await self.helper()
        self.mkcol_status = 403
        await adapter.send_image_file("test-room", self.local_file("f.png", PNG))
        self.assertFalse([r for r in self.dav_requests if r[0] == "PUT"])
        self.mkcol_status = 201
        await adapter.send_document("test-room", self.local_file("empty.txt", b""))
        await adapter.send_document("test-room", str(Path(SANDBOX.name) / "missing.txt"))
        await adapter.send_document("test-room", SANDBOX.name)  # a directory
        self.assertFalse(self.shares)
        self.assertEqual(len(self.received), 4)  # one notice each

    async def test_disconnected_adapter_does_not_upload(self):
        adapter = await self.helper()
        path = self.local_file("g.png", PNG)
        await adapter.disconnect()
        result = await adapter.send_image_file("test-room", path)
        self.assertFalse(result.success)
        self.assertFalse(self.dav_requests)

    async def test_oversized_outbound_file_is_not_uploaded(self):
        adapter = await self.helper(max_attachment_mb=1)
        result = await adapter.send_document("test-room", self.local_file("big", b"x" * (1024 * 1024 + 1)))
        self.assertFalse([r for r in self.dav_requests if r[0] == "PUT"])
        self.assertTrue(result.success)  # the notice went out
        self.assertEqual(len(self.received), 1)

    async def test_without_helper_outbound_media_sends_the_standard_notice(self):
        adapter = await self.connected()
        await adapter.send_image_file("test-room", self.local_file("e.png", PNG))
        self.assertFalse(self.dav_requests)
        self.assertEqual(len(self.received), 1)

    async def test_remote_image_url_is_fetched_and_shared(self):
        adapter = await self.helper()
        cached = self.local_file("remote.png", PNG)
        with patch("gateway.platforms.base.cache_image_from_url", AsyncMock(return_value=cached)):
            result = await adapter.send_image("test-room", "https://example.com/a.png", caption="look")
        self.assertTrue(result.success, result.error)
        self.assertEqual(json.loads(self.shares[-1]["talkMetaData"]), {"caption": "look"})
        with patch("gateway.platforms.base.cache_image_from_url", AsyncMock(side_effect=ValueError("blocked"))):
            await adapter.send_image("test-room", "https://example.com/b.png")
        self.assertEqual(self.received[-1][1]["message"], "https://example.com/b.png")

    async def test_bot_endpoint_never_sees_account_credentials(self):
        adapter = await self.helper()
        await adapter.send("test-room", "plain text")
        self.assertEqual(len(self.received), 1)  # the fake asserts no Authorization header


if __name__ == "__main__":
    run()
