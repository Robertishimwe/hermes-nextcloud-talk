"""Attachments: voice conversion safety, memory bounds and helper-account lookups."""
from harness import *  # noqa: F401,F403  (installs the sandbox first)
from harness import Harness
import contextlib
import tempfile
from nc_hardening import media

from test_media import PNG, file_param, share_payload


class _Proc:
    returncode = 1

    async def wait(self):
        return 1


class ReviewMediaTests(Harness):
    async def helper(self, **extra):
        return await self.connected(api_user="helper", api_password="helper-pw", **extra)

    async def deliver(self, adapter, value, nonce=NONCE):
        response = await self.post(adapter, value, nonce=nonce)
        while adapter._media_tasks:
            await asyncio.gather(*list(adapter._media_tasks), return_exceptions=True)
        return response

    def local_file(self, name, data):
        path = Path(SANDBOX.name) / name
        path.write_bytes(data)
        return str(path)

    def fake_ffmpeg(self, script):
        bindir = Path(SANDBOX.name) / "fakebin"
        bindir.mkdir(exist_ok=True)
        exe = bindir / "ffmpeg"
        exe.write_text("#!/bin/sh\n" + script)
        exe.chmod(0o755)
        return str(exe)

    @contextlib.contextmanager
    def converting(self, ffmpeg, spawn=None):
        """Run talk_voice_file with ``ffmpeg`` found; record temp dirs and processes."""
        dirs, procs = [], []
        real_spawn, real_mkdtemp = asyncio.create_subprocess_exec, tempfile.mkdtemp

        async def recording_spawn(*args, **kwargs):
            proc = await real_spawn(*args, **kwargs)
            procs.append(proc)
            return proc

        def mkdtemp(*args, **kwargs):
            dirs.append(real_mkdtemp(*args, **kwargs))
            return dirs[-1]

        with patch.object(media.shutil, "which", return_value=ffmpeg), \
             patch.object(media.asyncio, "create_subprocess_exec", spawn or recording_spawn), \
             patch.object(media.tempfile, "mkdtemp", mkdtemp):
            try:
                yield dirs, procs
            finally:
                for proc in procs:
                    if proc.returncode is None:
                        proc.kill()

    # -- M1: ffmpeg lifecycle ------------------------------------------------------
    async def test_cancelled_voice_conversion_leaves_no_process_or_temp_dir(self):
        source = self.local_file("slow.ogg", b"OggS" + b"\0" * 40)
        with self.converting(self.fake_ffmpeg("exec sleep 30\n")) as (dirs, procs):
            task = asyncio.create_task(media.talk_voice_file(source))
            for _ in range(200):
                if procs:
                    break
                await asyncio.sleep(0.01)
            self.assertEqual(len(procs), 1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertIsNotNone(procs[0].returncode)
        self.assertEqual(len(dirs), 1)
        self.assertFalse(os.path.exists(dirs[0]))

    async def test_ffmpeg_that_cannot_start_falls_back_to_plain_audio(self):
        source = self.local_file("a.ogg", b"OggS" + b"\0" * 40)
        spawn = AsyncMock(side_effect=OSError("exec format error"))
        with self.converting("/nonexistent/ffmpeg", spawn) as (dirs, _):
            self.assertEqual(await media.talk_voice_file(source), (source, None, False))
        self.assertTrue(all(not os.path.exists(d) for d in dirs))

    # -- M2: only local files of known audio types reach ffmpeg --------------------
    async def test_urls_protocols_and_unknown_types_never_reach_ffmpeg(self):
        spawn = AsyncMock(side_effect=AssertionError("ffmpeg must not run"))
        paths = ["http://example.invalid/a.ogg", "concat:/etc/hostname|b.ogg",
                 str(Path(SANDBOX.name) / "missing.ogg"), self.local_file("x.xyz", b"data")]
        with self.converting("/usr/bin/ffmpeg", spawn) as (dirs, _):
            for path in paths:
                self.assertEqual(await media.talk_voice_file(path), (path, None, False))
        spawn.assert_not_called()
        self.assertEqual(dirs, [])

    async def test_ffmpeg_reads_only_the_local_file_with_a_fixed_demuxer(self):
        for name, demuxer in (("a.ogg", "ogg"), ("b.opus", "ogg"), ("c.m4a", "mov"), ("d.webm", "matroska")):
            source = self.local_file(name, b"\0" * 40)
            spawn = AsyncMock(return_value=_Proc())
            with self.subTest(name=name), self.converting("/usr/bin/ffmpeg", spawn):
                self.assertEqual(await media.talk_voice_file(source), (source, None, False))
                args = spawn.call_args.args
                index = args.index("-i")
                self.assertEqual(args[index + 1], "file:" + os.path.abspath(source))
                self.assertEqual(args[args.index("-protocol_whitelist") + 1], "file")
                self.assertEqual(args[args.index("-f") + 1], demuxer)
                self.assertLess(args.index("-f"), index)

    # -- M5: memory bounds --------------------------------------------------------
    async def test_attachment_limit_is_capped_at_100_mb(self):
        with self.assertRaisesRegex(ValueError, "between 1 and 100"):
            self.make(max_attachment_mb=101)
        self.assertEqual(self.make(max_attachment_mb=100)._files, None)
        adapter = self.make(max_attachment_mb=100, api_user="helper", api_password="pw")
        self.assertEqual(adapter._files.max_bytes, 100 * 1024 * 1024)

    async def test_upload_is_streamed_from_the_file(self):
        adapter = await self.helper()
        sent = []
        real_put = adapter._session.put

        def put(url, data=None, **kwargs):
            sent.append(data)
            return real_put(url, data=data, **kwargs)

        with patch.object(adapter._session, "put", put):
            result = await adapter.send_document("test-room", self.local_file("r.bin", b"abc" * 1000))
        self.assertTrue(result.success, result.error)
        self.assertFalse(isinstance(sent[0], (bytes, bytearray)))
        self.assertEqual(self.dav[self.shares[-1]["path"].lstrip("/")], b"abc" * 1000)

    # -- M6: card lookup reads only the newest messages -----------------------------
    async def test_card_lookup_is_not_broken_by_a_long_chat_history(self):
        adapter = await self.helper()
        self.posted.extend({"id": 100 + i, "actorType": "users", "message": "x" * 40000, "referenceId": ""}
                           for i in range(40))
        self.response_body = ocs([])
        result = await adapter.send("test-room", "card")
        found = await adapter._files.find_by_reference("test-room", result.raw_response["reference_id"])
        self.assertEqual(found, str(self.posted[-1]["id"]))
        self.assertTrue(self.chat_limits and max(self.chat_limits) <= 5)

    # -- L1: helper user names that need quoting ------------------------------------
    async def test_search_fallback_works_for_an_email_style_helper_user(self):
        adapter = await self.connected(api_user="hermes@example.com", api_password="helper-pw")
        handoff = self.admit(adapter)
        self.dav["Talk/cat.png"] = PNG
        self.search_hrefs = ["/remote.php/dav/files/hermes%40example.com/Talk/cat.png"]
        await self.deliver(adapter, share_payload([file_param()], message="{file} look"))
        event = handoff.await_args.args[0]
        self.assertEqual(len(event.media_urls), 1)
        self.assertEqual(Path(event.media_urls[0]).read_bytes(), PNG)

    # -- L5: a vanished upload folder is recreated ----------------------------------
    async def test_upload_folder_removed_later_is_recreated_once(self):
        adapter = await self.helper()
        self.assertTrue((await adapter.send_image_file("test-room", self.local_file("a.png", PNG))).success)
        shares = len(self.shares)
        self.put_status = [409, 201]
        self.assertTrue((await adapter.send_image_file("test-room", self.local_file("b.png", PNG))).success)
        self.assertEqual(len(self.shares), shares + 1)
        self.assertEqual(len([r for r in self.dav_requests if r[0] == "MKCOL"]), 4)
        self.put_status = [404, 404, 201]
        await adapter.send_image_file("test-room", self.local_file("c.png", PNG))
        self.assertEqual(len(self.shares), shares + 1)
        self.assertEqual(self.put_status, [201])  # one retry only

    # -- L7: captions read through the helper render like webhook text -----------------
    async def test_mentions_in_a_caption_read_through_the_helper_are_rendered(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        self.dav["Talk/cat.png"] = PNG
        self.context[("test-room", "900")] = [{"id": 900, "message": "{mention-user1} look {file}", "messageParameters": {
            "mention-user1": {"type": "user", "id": "bob", "name": "Bob"},
            "file": dict(file_param(), path="Talk/cat.png")}}]
        lost = share_payload([], message="*{actor} shared a file which is no longer available*")
        await self.deliver(adapter, lost)
        self.assertEqual(handoff.await_args.args[0].text, "@Bob look")

    # -- L8: too many files ----------------------------------------------------------
    async def test_more_than_ten_files_keeps_ten_and_says_so(self):
        adapter = await self.helper()
        handoff = self.admit(adapter)
        files = [dict(file_param(file_id=str(i + 1), name=f"f{i}.png"), path=f"Talk/f{i}.png") for i in range(12)]
        for i in range(12):
            self.dav[f"Talk/f{i}.png"] = PNG
        self.context[("test-room", "900")] = [{"id": 900, "messageParameters": {
            ("file" if i == 0 else f"file{i}"): f for i, f in enumerate(files)}}]
        response = await self.deliver(adapter, share_payload(files, message="{file} twelve"))
        self.assertEqual(response.status, 200)
        event = handoff.await_args.args[0]
        self.assertEqual(len(event.media_urls), 10)
        self.assertIn("[2 more attachments were not downloaded]", event.text)
