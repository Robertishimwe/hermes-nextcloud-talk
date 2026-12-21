"""Reactions for the Talk adapter.

Talk bots have no typing indicator and no buttons, but they can react to
messages and (with the bot ``reaction`` feature) receive the reactions people
add. That gives a working indicator (👀, then ✅ or ❌) and tappable answers
for exec approvals, clarify questions and slash-command confirmations.
Typed /approve, /deny and free-text answers keep working alongside.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field

from gateway.platforms.base import SendResult

from .protocol import positive_id, room_token

logger = logging.getLogger(__name__)

EYES, CHECK, CROSS = "\U0001f440", "\u2705", "\u274c"
APPROVAL_EMOJI = {"once": "\U0001f44d", "session": "\U0001f501", "always": "\u267e\ufe0f", "deny": "\U0001f44e"}
APPROVAL_LEGEND = {"once": "run it once", "session": "allow for this session",
                   "always": "always allow", "deny": "deny"}
CONFIRM_EMOJI = {"once": "\U0001f44d", "always": "\u267e\ufe0f", "cancel": "\U0001f44e"}
KEYCAPS = [f"{n}\ufe0f\u20e3" for n in range(1, 10)] + ["\U0001f51f"]
PROMPT_LIMIT = 256
MAX_PENDING_ANSWERS = 32
# How long a card listens for reactions. Hermes decides whether an answer is still valid
# (a late tap gets "expired"), so this only bounds memory; it is not the approval timeout.
CARD_TTL = 24 * 3600
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+")


def display_name(name):
    """A reactor's display name safe to quote in a reply: no mentions, no line
    breaks or control characters, at most 64 characters."""
    cleaned = " ".join(_CONTROL.sub(" ", str(name or "")).replace("@", "").split())
    return cleaned[:64].strip() or "someone"


def emoji_key(emoji):
    """Compare emoji without variation selectors (clients differ on U+FE0F)."""
    return emoji.replace("\ufe0f", "") if isinstance(emoji, str) else ""


@dataclass
class _Prompt:
    kind: str                      # "approval" | "clarify" | "confirm"
    chat_id: str
    message_id: str
    session_key: str
    ref: str                       # approval request id, clarify id or confirm id
    choices: dict                  # emoji key -> answer
    seeded: list                   # emoji the bot added, removed once answered
    expires_at: float
    resolved: bool = field(default=False)
    refused: set = field(default_factory=set)  # user ids already told they may not answer


class ReactionsMixin:
    _ACK_EMOJI, _OK_EMOJI, _FAIL_EMOJI = EYES, CHECK, CROSS

    def _init_reactions(self, enabled):
        self._reactions_on = enabled
        self._prompts = {}
        self._prompt_tasks = set()

    def _reactions_enabled(self):
        return self._reactions_on

    # -- bot reaction calls ----------------------------------------------------
    async def _bot_reaction(self, method, chat_id, message_id, emoji):
        """Signed bot call; never raises. True on success."""
        if not self._session or self._session.closed:
            return False
        try:
            url = (f"{self._base_url}/ocs/v2.php/apps/spreed/api/v1/bot/{room_token(chat_id)}"
                   f"/reaction/{positive_id(message_id)}")
            random_value = self._make_random()
            async with self._session.request(method, url, json={"reaction": emoji}, allow_redirects=False,
                                             timeout=self._lookup_timeout, headers={
                                                 "X-Nextcloud-Talk-Bot-Random": random_value,
                                                 "X-Nextcloud-Talk-Bot-Signature": self._sign_outbound(random_value, emoji),
                                                 "OCS-APIRequest": "true", "Accept": "application/json"}) as response:
                return response.status in {200, 201}
        except Exception:
            logger.debug("[nextcloud-talk] Reaction %s failed", method)
            return False

    async def _add_reaction(self, chat_id, message_id, emoji):
        return await self._bot_reaction("POST", chat_id, message_id, emoji)

    async def _remove_reaction(self, chat_id, message_id, emoji=EYES):
        return await self._bot_reaction("DELETE", chat_id, message_id, emoji)

    async def on_processing_start(self, event):
        chat_id = getattr(event.source, "chat_id", None)
        if self._reactions_on and chat_id and event.message_id:
            await self._add_reaction(chat_id, event.message_id, EYES)

    # -- prompt cards ----------------------------------------------------------
    async def _send_card(self, kind, chat_id, text, session_key, ref, choices, metadata=None, ttl=CARD_TTL):
        """Post ``text`` and seed one reaction per choice (emoji -> answer)."""
        result = await self.send(chat_id, text, metadata=metadata)
        if result.success and not result.message_id and self._reactions_on and self._files is not None:
            reference = (result.raw_response or {}).get("reference_id")
            found = await self._files.find_by_reference(chat_id, reference) if reference else None
            if found:
                result = SendResult(success=True, message_id=found, raw_response=result.raw_response)
            else:
                logger.warning("[nextcloud-talk] Card posted but not found; answer it by typing")
        if not (result.success and result.message_id and self._reactions_on):
            return result
        while len(self._prompts) >= PROMPT_LIMIT:
            self._prompts.pop(next(iter(self._prompts)))
        prompt = _Prompt(kind, chat_id, str(result.message_id), session_key, ref,
                         {emoji_key(e): answer for e, answer in choices.items()}, [], time.monotonic() + ttl)
        self._prompts[(chat_id, prompt.message_id)] = prompt
        for emoji in choices:
            if await self._add_reaction(chat_id, prompt.message_id, emoji):
                prompt.seeded.append(emoji)
        return result

    async def _send_exec_approval_prompt(self, prompt):
        choices = [c for c in prompt.choices if c in APPROVAL_EMOJI]
        legend = "\n".join(f"{APPROVAL_EMOJI[c]} {APPROVAL_LEGEND[c]}" for c in choices)
        typed = ("\n\nOr type /approve, /approve session, /approve always or /deny."
                 if "once" in choices else "\n\nOr type /deny.")
        text = f"{prompt.text}\n\nReact to answer:\n{legend}{typed}"
        return await self._send_card("approval", prompt.chat_id, text, prompt.session_key, prompt.request_id or "",
                                     {APPROVAL_EMOJI[c]: c for c in choices}, prompt.metadata)

    async def send_clarify(self, chat_id, question, choices, clarify_id, session_key, metadata=None):
        if not choices or len(choices) > len(KEYCAPS) or not self._reactions_on:
            return await super().send_clarify(chat_id, question, choices, clarify_id, session_key, metadata)
        from approval.clarify_gateway import mark_awaiting_text
        mark_awaiting_text(clarify_id)  # a typed answer still resolves it
        lines = [question, ""] + [f"{KEYCAPS[i]} {choice}" for i, choice in enumerate(choices)]
        lines += ["", "React with a number, or type your answer."]
        return await self._send_card("clarify", chat_id, "\n".join(lines), session_key, clarify_id,
                                     {KEYCAPS[i]: str(choice) for i, choice in enumerate(choices)}, metadata)

    async def send_slash_confirm(self, chat_id, title, message, session_key, confirm_id, metadata=None):
        if not self._reactions_on:
            return await super().send_slash_confirm(chat_id, title, message, session_key, confirm_id, metadata)
        text = (f"{title}\n\n{message}\n\nReact to answer:\n{CONFIRM_EMOJI['once']} once\n"
                f"{CONFIRM_EMOJI['always']} always\n{CONFIRM_EMOJI['cancel']} cancel")
        return await self._send_card("confirm", chat_id, text, session_key, confirm_id,
                                     {e: c for c, e in CONFIRM_EMOJI.items()}, metadata)

    # -- inbound reactions -----------------------------------------------------
    def _accept_reaction(self, room, message_id, emoji, user_id, name, actor_id):
        """Called from the webhook; answers in a task so Talk gets its 200 at once."""
        prompt = self._prompts.get((room, message_id))
        if prompt is None or prompt.resolved or actor_id.startswith("bots/"):
            return
        answer = prompt.choices.get(emoji_key(emoji))
        if answer is None or len(self._prompt_tasks) >= MAX_PENDING_ANSWERS:
            return
        task = asyncio.create_task(self._answer(prompt, answer, user_id, display_name(name)))
        self._prompt_tasks.add(task)
        task.add_done_callback(self._prompt_tasks.discard)

    async def _answer(self, prompt, answer, user_id, name):
        try:
            source = await self._source(prompt.chat_id, user_id, name, False)
            if not self._may_answer(source) or prompt.resolved:
                return
            if time.monotonic() > prompt.expires_at:
                self._close(prompt)
                return
            handler = {"approval": self._answer_approval, "clarify": self._answer_clarify,
                       "confirm": self._answer_confirm}[prompt.kind]
            await handler(prompt, answer, user_id, name)
        except Exception:
            logger.warning("[nextcloud-talk] Reaction answer failed")

    def _may_answer(self, source):
        """The gateway's allowlist verdict, the same check Hermes uses for button taps.

        Fails closed: no check registered, an error or an unknown verdict means no answer.
        Called directly, because the base class logs the user id when the check fails."""
        check = self._authorization_check
        if check is None or not source.user_id:
            return False
        try:
            return check(source.user_id, source.chat_type, source.chat_id) is True
        except Exception:
            logger.warning("[nextcloud-talk] Reaction authorization check failed")
            return False

    def _close(self, prompt):
        prompt.resolved = True
        self._prompts.pop((prompt.chat_id, prompt.message_id), None)

    async def _finish(self, prompt, reply):
        self._close(prompt)
        for emoji in prompt.seeded:
            await self._remove_reaction(prompt.chat_id, prompt.message_id, emoji)
        if reply:
            await self.send(prompt.chat_id, reply, reply_to=prompt.message_id)

    async def _refused(self, prompt, requester, user_id):
        if user_id in prompt.refused:  # tell each person once per card
            return
        prompt.refused.add(user_id)
        from gateway.approval_actor import refusal_text
        await self.send(prompt.chat_id, refusal_text(requester), reply_to=prompt.message_id)

    async def _answer_approval(self, prompt, choice, user_id, name):
        from approval.gate import resolve_gateway_approval_card
        from gateway.approval_actor import approval_refusal
        requester = approval_refusal(prompt.session_key, user_id, extra=self.config.extra,
                                     request_id=prompt.ref or None, choice=choice)
        if requester:
            return await self._refused(prompt, requester, user_id)
        count = resolve_gateway_approval_card(prompt.session_key, choice, prompt.ref or None,
                                              actor_id=user_id, extra=self.config.extra)
        if count:
            verdict = "denied" if choice == "deny" else f"approved ({APPROVAL_LEGEND[choice]})"
            await self._finish(prompt, f"{APPROVAL_EMOJI[choice]} {verdict} by {name}")
        else:
            await self._finish(prompt, "\u231b Approval expired, the command was not run. Ask me again if you still want it.")

    async def _answer_clarify(self, prompt, choice, user_id, name):
        from approval.clarify_gateway import resolve_gateway_clarify
        from gateway.approval_actor import clarify_refusal
        requester = clarify_refusal(prompt.ref, user_id, extra=self.config.extra)
        if requester:
            return await self._refused(prompt, requester, user_id)
        resolved = resolve_gateway_clarify(prompt.ref, choice)
        await self._finish(prompt, f"Answered by {name}: {choice}" if resolved else "This question has expired.")

    async def _answer_confirm(self, prompt, choice, user_id, name):
        from approval.slash_confirm import resolve
        from gateway.approval_actor import slash_confirm_refusal
        requester = slash_confirm_refusal(prompt.session_key, prompt.ref, user_id, extra=self.config.extra)
        if requester:
            return await self._refused(prompt, requester, user_id)
        await self._finish(prompt, None)  # closes the card before the (slow) command runs
        result = await resolve(prompt.session_key, prompt.ref, choice)
        if result:
            await self.send(prompt.chat_id, result)
