"""Pair a captionless attachment with the text the user sends right after it.

On a phone people send the picture first and type the question second. Hermes
asks "What do you see in this image?" for any image without text, which is the
wrong answer when the image belongs to the conversation. So an attachment that
arrives without a caption waits a few seconds for the same person's next text
in the same room. Both then reach the agent as one message. If no text comes,
the attachment goes on with a note asking the agent to infer the intent.
"""
from __future__ import annotations

import asyncio
import logging

from gateway.platforms.base import MessageEvent, MessageType

logger = logging.getLogger(__name__)

PAIR_WINDOW = 5.0

NO_MESSAGE_NOTE = (
    "[Shared without a message. Work out the intent from the conversation first: if it adds to "
    "what we were discussing, use it that way. Otherwise describe it briefly and ask how to proceed.]"
)


class _Hold:
    __slots__ = ("event", "base", "texts", "downloads", "timer", "source", "message_id")

    def __init__(self):
        self.source = None  # of the attachment, for a hold whose downloads all failed
        self.message_id = None
        self.event = None   # merged media event, once a download finished
        self.base = []      # attachment notes and inlined text files
        self.texts = []     # (message_id, source, text) typed after the attachment
        self.downloads = 0  # captionless attachments still being fetched
        self.timer = None


class PairingMixin:
    """Holds captionless attachments per (room, user) for PAIR_WINDOW seconds."""

    PAIR_WINDOW = PAIR_WINDOW

    def _init_pairing(self):
        self._holds = {}
        self._closing = False  # set by the adapter's cleanup: holds then never flush

    def _hold_start(self, key):
        """A captionless attachment is downloading; texts that follow wait for it."""
        hold = self._holds.setdefault(key, _Hold())
        hold.downloads += 1
        self._hold_cancel_timer(hold)

    def _hold_done(self, key, event, source=None, message_id=None):
        """The download finished (event) or failed (None)."""
        hold = self._holds.get(key)
        if hold is None or self._closing:
            return
        hold.downloads -= 1
        if source is not None:
            hold.source, hold.message_id = source, message_id
        if event is not None and event.media_urls:
            if hold.event is None:
                hold.event = event
            else:
                for field in ("media_urls", "media_types", "media_filenames", "media_text_inlined"):
                    getattr(hold.event, field).extend(getattr(event, field))
        if event is not None and event.text:
            hold.base.append(event.text)
        if hold.downloads:
            return
        if hold.texts:
            self._spawn_flush(key)
        elif hold.event is None and not hold.base:
            self._holds.pop(key, None)
        else:
            self._hold_arm_timer(key, hold)

    def _hold_take_text(self, key, message_id, source, text):
        """True if the text was attached to a waiting attachment and will be admitted with it."""
        hold = self._holds.get(key)
        if hold is None:
            return False
        if text.startswith("/"):
            # A command is not a caption. The attachment is released alone, in its
            # own task, so it is not guaranteed to reach the agent before the command.
            self._hold_cancel_timer(hold)
            if not hold.downloads:
                self._spawn_flush(key)
            return False
        hold.texts.append((message_id, source, text))
        if not hold.downloads:
            self._hold_cancel_timer(hold)
            self._spawn_flush(key)
        return True

    def _hold_cancel_timer(self, hold):
        if hold.timer is not None and not hold.timer.done():
            hold.timer.cancel()
        hold.timer = None

    def _hold_arm_timer(self, key, hold):
        self._hold_cancel_timer(hold)
        if self._closing:
            return

        async def expire():
            await asyncio.sleep(self.PAIR_WINDOW)
            hold.timer = None
            await self._hold_flush(key)

        hold.timer = self._track(asyncio.create_task(expire()))

    def _spawn_flush(self, key):
        if not self._closing:
            self._track(asyncio.create_task(self._hold_flush(key)))

    def _track(self, task):
        self._media_tasks.add(task)
        task.add_done_callback(self._media_tasks.discard)
        return task

    async def _hold_flush(self, key):
        hold = self._holds.pop(key, None)
        if hold is None:
            return
        self._hold_cancel_timer(hold)
        event = hold.event
        typed = [text for _, _, text in hold.texts]
        if event is None:
            # Every download failed: the notes and any typed text still go through.
            if not hold.texts and not hold.base:
                return
            mid, source, _ = hold.texts[-1] if hold.texts else (hold.message_id, hold.source, None)
            if source is None:
                return
            event = MessageEvent(text="", message_type=MessageType.TEXT, source=source, message_id=mid)
        elif hold.texts:
            event.message_id, event.source, _ = hold.texts[-1]
        event.text = "\n\n".join(part for part in (*hold.base, *(typed or [NO_MESSAGE_NOTE])) if part)
        logger.info("[nextcloud-talk] Attachment admitted %s", "with the next message" if typed else "alone")
        try:
            await self.handle_message(event)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("[nextcloud-talk] Message with attachments could not be admitted")
            return
        if getattr(event, "_gateway_accepted", None) is False:
            logger.warning("[nextcloud-talk] Gateway refused a held attachment")
