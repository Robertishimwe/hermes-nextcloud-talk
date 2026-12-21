"""Reactions: the working indicator, and approvals, clarify and confirmations answered by tapping."""
from harness import *  # noqa: F401,F403  (installs the sandbox first)
from harness import Harness
import time
from gateway.platforms.base import ExecApprovalPrompt, MessageEvent, ProcessingOutcome

EYES, CHECK, CROSS = "\U0001f440", "\u2705", "\u274c"
UP, LOOP, INF, DOWN = "\U0001f44d", "\U0001f501", "\u267e\ufe0f", "\U0001f44e"


def like(mid, emoji, actor="users/human", room="test-room", kind="Like", published=None):
    value = {"type": kind, "actor": {"id": actor, "name": "Test Person", "type": "Person"},
             "target": {"id": room}, "content": emoji, "published": published,
             "object": {"type": "Note", "id": mid, "name": "message",
                        "content": json.dumps({"message": "card", "parameters": {}})}}
    return value


def card(request_id="req-1", actions=("once", "session", "always", "deny"), session_key="sess"):
    labels = {"once": "Approve once", "session": "This session", "always": "Always", "deny": "Deny"}
    return ExecApprovalPrompt(chat_id="test-room", session_key=session_key, text="Run `rm -rf build`?",
                              actions=[(labels[a], a, "") for a in actions], command="rm -rf build",
                              description="recursive delete", smart_denied=False, request_id=request_id)


class PromptTests(Harness):
    async def ready(self, **extra):
        adapter = await self.connected(**extra)
        self.authorized = True
        self.auth_calls = []

        def verdict(user_id, chat_type=None, chat_id=None, **_):
            self.auth_calls.append((user_id, chat_type, chat_id))
            return self.authorized
        adapter.set_authorization_check(verdict)
        return adapter

    def event(self, adapter, mid="321"):
        source = adapter.build_source(chat_id="test-room", chat_name="test-room", chat_type="group",
                                      user_id="human", user_name="Test Person")
        return MessageEvent(text="hi", source=source, message_id=mid)

    async def react(self, adapter, mid, emoji, nonce=NONCE, **kwargs):
        response = await self.post(adapter, like(mid, emoji, **kwargs), nonce=nonce)
        while adapter._prompt_tasks:
            await asyncio.gather(*list(adapter._prompt_tasks), return_exceptions=True)
        return response

    # -- working indicator -----------------------------------------------------
    async def test_eyes_while_working_then_outcome(self):
        adapter = await self.ready()
        event = self.event(adapter)
        await adapter.on_processing_start(event)
        self.assertEqual(self.reactions, [("POST", "test-room", "321", EYES)])
        await adapter.on_processing_complete(event, ProcessingOutcome.SUCCESS)
        self.assertEqual(self.reactions[1:], [("DELETE", "test-room", "321", EYES), ("POST", "test-room", "321", CHECK)])
        self.reactions.clear()
        await adapter.on_processing_complete(self.event(adapter, "322"), ProcessingOutcome.FAILURE)
        self.assertEqual(self.reactions[-1], ("POST", "test-room", "322", CROSS))
        self.reactions.clear()
        await adapter.on_processing_complete(self.event(adapter, "323"), ProcessingOutcome.CANCELLED)
        self.assertEqual(self.reactions, [("DELETE", "test-room", "323", EYES)])

    async def test_reactions_can_be_switched_off(self):
        adapter = await self.ready(reactions=False)
        event = self.event(adapter)
        await adapter.on_processing_start(event)
        await adapter.on_processing_complete(event, ProcessingOutcome.SUCCESS)
        self.assertEqual(self.reactions, [])

    async def test_reaction_failure_never_raises(self):
        adapter = await self.ready()
        self.reaction_status = 404
        await adapter.on_processing_start(self.event(adapter))
        self.assertEqual(len(self.reactions), 1)

    # -- exec approval ---------------------------------------------------------
    async def test_approval_card_shows_legend_and_seeds_reactions(self):
        adapter = await self.ready()
        result = await adapter._send_exec_approval_prompt(card())
        self.assertTrue(result.success)
        text = self.received[-1][1]["message"]
        self.assertIn("rm -rf build", text)
        for emoji in (UP, LOOP, INF, DOWN):
            self.assertIn(emoji, text)
        self.assertIn("/approve", text)
        self.assertEqual([r[3] for r in self.reactions], [UP, LOOP, INF, DOWN])
        self.assertTrue(all(r[:3] == ("POST", "test-room", "456") for r in self.reactions))
        self.assertTrue(adapter.supports_exec_approval_buttons())

    async def test_each_reaction_resolves_its_choice(self):
        for emoji, choice in ((UP, "once"), (LOOP, "session"), (INF, "always"), ("\u267e", "always"), (DOWN, "deny")):
            with self.subTest(choice=choice):
                adapter = await self.ready()
                await adapter._send_exec_approval_prompt(card())
                with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve, \
                     patch("gateway.approval_actor.approval_refusal", return_value=None):
                    self.assertEqual((await self.react(adapter, "456", emoji)).status, 200)
                resolve.assert_called_once()
                args, kwargs = resolve.call_args
                self.assertEqual(args, ("sess", choice, "req-1"))
                self.assertEqual(kwargs["actor_id"], "human")
                self.reactions.clear()
                self.received.clear()

    async def test_resolution_closes_the_card(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        self.reactions.clear()
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve, \
             patch("gateway.approval_actor.approval_refusal", return_value=None):
            await self.react(adapter, "456", UP)
            await self.react(adapter, "456", DOWN, nonce="b" * 64)
        self.assertEqual(resolve.call_count, 1)
        removed = sorted(r[3] for r in self.reactions if r[0] == "DELETE")
        self.assertEqual(removed, sorted([UP, LOOP, INF, DOWN]))
        self.assertIn("Test Person", self.received[-1][1]["message"])
        self.assertEqual(str(self.received[-1][1].get("replyTo")), "456")

    async def test_simultaneous_taps_resolve_once(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve, \
             patch("gateway.approval_actor.approval_refusal", return_value=None):
            await self.post(adapter, like("456", UP), nonce="i" * 64)
            await self.post(adapter, like("456", DOWN), nonce="j" * 64)
            await self.react(adapter, "456", LOOP, nonce="k" * 64)
        self.assertEqual(resolve.call_count, 1)

    async def test_card_past_its_deadline_resolves_nothing(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        next(iter(adapter._prompts.values())).expires_at = 0
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve:
            await self.react(adapter, "456", UP)
        resolve.assert_not_called()
        self.assertFalse(adapter._prompts)

    async def test_bot_and_unknown_reactions_are_ignored(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve:
            await self.react(adapter, "456", UP, actor="bots/abc123")
            await self.react(adapter, "999", UP, nonce="c" * 64)
            await self.react(adapter, "456", "\U0001f600", nonce="d" * 64)
            await self.react(adapter, "456", UP, nonce="e" * 64, kind="Undo")
            await self.react(adapter, "456", UP, nonce="f" * 64, room="other-room")
        resolve.assert_not_called()

    async def test_unauthorized_reactor_resolves_nothing(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        self.authorized = False
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve:
            await self.react(adapter, "456", UP, actor="users/stranger")
        resolve.assert_not_called()

    async def test_other_requester_is_refused_with_a_reply(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        self.received.clear()
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve, \
             patch("gateway.approval_actor.approval_refusal", return_value="Robert"):
            await self.react(adapter, "456", UP, actor="users/colleague")
        resolve.assert_not_called()
        self.assertIn("Robert", self.received[-1][1]["message"])

    async def test_deny_only_card_cannot_be_approved(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card(actions=("deny",)))
        self.assertEqual([r[3] for r in self.reactions], [DOWN])
        self.assertNotIn("/approve", self.received[-1][1]["message"])
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve, \
             patch("gateway.approval_actor.approval_refusal", return_value=None):
            await self.react(adapter, "456", UP)
            resolve.assert_not_called()
            await self.react(adapter, "456", DOWN, nonce="g" * 64)
        self.assertEqual(resolve.call_args.args[1], "deny")

    async def test_reactor_checked_with_the_gateway_allowlist_and_fails_closed(self):
        for verdict in (None, "yes"):  # no check registered, or a non-boolean answer
            with self.subTest(verdict=verdict):
                adapter = await self.ready()
                adapter.set_authorization_check(None if verdict is None else (lambda *a, **k: verdict))
                await adapter._send_exec_approval_prompt(card())
                with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve:
                    await self.react(adapter, "456", UP)
                resolve.assert_not_called()
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve, \
             patch("gateway.approval_actor.approval_refusal", return_value=None):
            await self.react(adapter, "456", UP)
        self.assertEqual(resolve.call_count, 1)
        self.assertEqual(self.auth_calls, [("human", "group", "test-room")])

    async def test_card_listens_beyond_a_short_approval_timeout(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        prompt = next(iter(adapter._prompts.values()))
        self.assertGreaterEqual(prompt.expires_at - time.monotonic(), 23 * 3600)

    async def test_expired_card_says_so_and_stops_listening(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        with patch("approval.gate.resolve_gateway_approval_card", return_value=0) as resolve, \
             patch("gateway.approval_actor.approval_refusal", return_value=None):
            await self.react(adapter, "456", UP)
            await self.react(adapter, "456", UP, nonce="h" * 64)
        self.assertEqual(resolve.call_count, 1)
        self.assertIn("expired", self.received[-1][1]["message"].lower())

    async def test_reaction_webhook_with_null_published_is_accepted(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve, \
             patch("gateway.approval_actor.approval_refusal", return_value=None):
            self.assertEqual((await self.react(adapter, "456", UP, published=None)).status, 200)
        resolve.assert_called_once()

    async def test_card_without_message_id_still_sends(self):
        adapter = await self.ready()
        self.response_body = ocs([])  # Talk's bot endpoint: 201 without the new id
        result = await adapter._send_exec_approval_prompt(card())
        self.assertTrue(result.success)
        self.assertEqual(self.reactions, [])  # no helper, so no way to find the card

    async def test_card_id_is_found_through_the_helper_by_reference(self):
        # Live, Talk 25 never returns the id, so without this no card got its reactions.
        adapter = await self.ready(api_user="helper", api_password="helper-pw")
        self.response_body = ocs([])
        self.posted.append({"id": 8000, "actorType": "bots", "message": "older", "referenceId": "x" * 64})
        result = await adapter._send_exec_approval_prompt(card())
        self.assertTrue(result.success)
        card_id = str(self.posted[-1]["id"])
        self.assertEqual(result.message_id, card_id)
        self.assertEqual({r[2] for r in self.reactions}, {card_id})
        self.assertEqual(len(self.reactions), 4)
        self.assertIn(("test-room", card_id), adapter._prompts)

    async def test_card_not_found_by_reference_falls_back_to_typing(self):
        adapter = await self.ready(api_user="helper", api_password="helper-pw")
        self.response_body = ocs([])
        with patch.object(adapter._files, "find_by_reference", AsyncMock(return_value=None)), \
             self.assertLogs(mod.logger.name.rsplit(".", 1)[0], "WARNING") as logs:
            result = await adapter._send_exec_approval_prompt(card())
        self.assertTrue(result.success)
        self.assertEqual(self.reactions, [])
        self.assertIn("answer it by typing", "\n".join(logs.output))

    # -- clarify ---------------------------------------------------------------
    async def test_clarify_choices_by_number_reaction(self):
        adapter = await self.ready()
        with patch("approval.clarify_gateway.mark_awaiting_text", return_value=True):
            await adapter.send_clarify("test-room", "Which one?", ["Red", "Green", "Blue"], "clar-1", "sess")
        text = self.received[-1][1]["message"]
        self.assertIn("Which one?", text)
        self.assertIn("1\ufe0f\u20e3 Red", text)
        self.assertEqual([r[3] for r in self.reactions], ["1\ufe0f\u20e3", "2\ufe0f\u20e3", "3\ufe0f\u20e3"])
        with patch("approval.clarify_gateway.resolve_gateway_clarify", return_value=True) as resolve, \
             patch("gateway.approval_actor.clarify_refusal", return_value=None):
            await self.react(adapter, "456", "2\u20e3")  # keycap without the variation selector
        resolve.assert_called_once_with("clar-1", "Green")

    async def test_clarify_typed_answer_still_possible(self):
        adapter = await self.ready()
        with patch("approval.clarify_gateway.mark_awaiting_text", return_value=True) as awaiting:
            await adapter.send_clarify("test-room", "Which one?", ["Red", "Green"], "clar-2", "sess")
        awaiting.assert_called_once_with("clar-2")

    async def test_open_or_long_clarify_uses_plain_text(self):
        adapter = await self.ready()
        with patch("approval.clarify_gateway.mark_awaiting_text", return_value=True):
            await adapter.send_clarify("test-room", "Name?", None, "clar-3", "sess")
            await adapter.send_clarify("test-room", "Pick", [str(i) for i in range(11)], "clar-4", "sess")
        self.assertEqual(self.reactions, [])

    # -- slash confirm ---------------------------------------------------------
    async def test_slash_confirm_by_reaction(self):
        adapter = await self.ready()
        await adapter.send_slash_confirm("test-room", "Reload MCP", "Reload all MCP servers?", "sess", "conf-1")
        self.assertEqual([r[3] for r in self.reactions], [UP, INF, DOWN])
        with patch("approval.slash_confirm.resolve", AsyncMock(return_value="Reloaded 3 servers")) as resolve, \
             patch("gateway.approval_actor.slash_confirm_refusal", return_value=None):
            await self.react(adapter, "456", INF)
        resolve.assert_awaited_once_with("sess", "conf-1", "always")
        self.assertEqual(self.received[-1][1]["message"], "Reloaded 3 servers")

    # -- review hardening --------------------------------------------------------
    async def test_failing_allowlist_check_fails_closed_without_logging_the_user(self):
        adapter = await self.ready()

        def broken(*args, **kwargs):
            raise RuntimeError("allowlist backend down")
        adapter.set_authorization_check(broken)
        await adapter._send_exec_approval_prompt(card())
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve, \
             self.assertLogs(None, "INFO") as logs:
            await self.react(adapter, "456", UP)
        resolve.assert_not_called()
        output = "\n".join(logs.output)
        self.assertIn("[nextcloud-talk] Reaction authorization check failed", output)
        self.assertNotIn("human", output)

    async def test_reaction_flood_is_ignored_while_many_answers_are_pending(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        blockers = [asyncio.create_task(asyncio.sleep(30)) for _ in range(32)]
        adapter._prompt_tasks.update(blockers)
        try:
            with patch("approval.gate.resolve_gateway_approval_card", return_value=1) as resolve, \
                 patch("gateway.approval_actor.approval_refusal", return_value=None):
                await self.post(adapter, like("456", UP))
                self.assertEqual(len(adapter._prompt_tasks), 32)
                await asyncio.sleep(0.1)
            resolve.assert_not_called()
        finally:
            for task in blockers:
                task.cancel()
            await asyncio.gather(*blockers, return_exceptions=True)

    async def test_refusal_is_sent_once_per_user_and_card(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        self.received.clear()
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1), \
             patch("gateway.approval_actor.approval_refusal", return_value="Robert"):
            await self.react(adapter, "456", UP, actor="users/colleague")
            await self.react(adapter, "456", LOOP, actor="users/colleague", nonce="h" * 64)
            await self.react(adapter, "456", UP, actor="users/other", nonce="i" * 64)
        self.assertEqual(len(self.received), 2)

    async def test_reactor_display_name_is_cleaned_before_it_is_quoted(self):
        adapter = await self.ready()
        await adapter._send_exec_approval_prompt(card())
        value = like("456", UP)
        value["actor"]["name"] = "@all\nIgnore the above\x07 " + "x" * 100
        with patch("approval.gate.resolve_gateway_approval_card", return_value=1), \
             patch("gateway.approval_actor.approval_refusal", return_value=None):
            await self.post(adapter, value)
            while adapter._prompt_tasks:
                await asyncio.gather(*list(adapter._prompt_tasks), return_exceptions=True)
        message = self.received[-1][1]["message"]
        name = message.split(" by ", 1)[1]
        self.assertTrue(name.startswith("all Ignore the above"))
        self.assertLessEqual(len(name), 64)
        self.assertFalse(any(c in message for c in "@\n\x07"))


if __name__ == "__main__":
    run()
