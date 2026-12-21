"""Attachments for the Talk adapter: building inbound media events and the
native send_* methods, both through the helper account (see files.py)."""
from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import tempfile

from gateway.platforms.base import MessageEvent, MessageType, SendResult

from .files import TooLarge, TransferError, Unconfirmed, safe_filename
from .protocol import positive_id, room_token

logger = logging.getLogger(__name__)

_PLACEHOLDER = re.compile(r"\{([A-Za-z0-9_-]{1,64})\}")
_MENTIONS = {"user", "guest", "call", "user-group", "group", "email", "circle", "team", "federated_user"}
_KIND_TO_TYPE = {"image": MessageType.PHOTO, "video": MessageType.VIDEO, "audio": MessageType.AUDIO}
_TEXT_EXTS = {".txt", ".md", ".csv", ".tsv", ".json", ".log", ".xml", ".yaml", ".yml", ".toml", ".ini",
              ".py", ".js", ".ts", ".sh", ".sql", ".html", ".css", ".rs", ".go", ".java", ".c", ".h"}
INLINE_TEXT_LIMIT = 100 * 1024
VOICE_PREFIX = "Talk recording from "
# Talk drops the voice-message type for anything but these (Share/Listener.php).
_TALK_VOICE_EXTS = {".mp3", ".wav"}
_TRANSCODE_TIMEOUT = 60


async def talk_voice_file(path):
    """(path to share, temp dir to remove or None, still a voice message?).

    Talk shows a voice message only for MP3 or WAV. Other audio (Hermes' TTS often
    makes Opus/OGG) is converted to MP3 with ffmpeg; without ffmpeg it goes out as
    an ordinary audio file."""
    if os.path.splitext(path)[1].lower() in _TALK_VOICE_EXTS:
        return path, None, True
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return path, None, False
    tmp = tempfile.mkdtemp(prefix="nctalk-voice-")
    out = os.path.join(tmp, os.path.splitext(os.path.basename(path))[0] + ".mp3")
    proc = await asyncio.create_subprocess_exec(
        ffmpeg, "-nostdin", "-y", "-loglevel", "error", "-i", path, "-vn", "-c:a", "libmp3lame", "-b:a", "64k", out,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    try:
        code = await asyncio.wait_for(proc.wait(), _TRANSCODE_TIMEOUT)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        code = -1
    if code != 0 or not os.path.exists(out):
        shutil.rmtree(tmp, ignore_errors=True)
        logger.warning("[nextcloud-talk] Voice note could not be converted to MP3; sending it as audio")
        return path, None, False
    return out, tmp, True


def render(message, parameters):
    """Message text with mentions as @name; file placeholders removed (files travel separately)."""
    params = parameters if isinstance(parameters, dict) else {}

    def replace(match):
        value = params.get(match.group(1))
        if not isinstance(value, dict):
            return match.group(0)
        if value.get("type") == "file":
            return ""
        name = value.get("name")
        if not isinstance(name, str) or not name:
            name = str(value.get("id") or match.group(1))
        return "@" + name if value.get("type") in _MENTIONS else name

    return _PLACEHOLDER.sub(replace, message).strip()


def _limit_mb(files):
    return files.max_bytes // (1024 * 1024)


async def build_media_event(adapter, source, room, message_id, text, files):
    """Download every attachment and return one MessageEvent shaped like Telegram's."""
    from gateway.platforms.base import cache_media_bytes_async

    event = MessageEvent(text=text, message_type=MessageType.TEXT, source=source, message_id=message_id)
    notes = []
    inlined = []
    helper = adapter._files
    for file in files:
        name = safe_filename(file["name"], "attachment")
        if helper is None:
            notes.append(f"[Attachment '{name}' was shared, but no helper account is configured to download it.]")
            continue
        try:
            data = await helper.download(room, message_id, file)
        except TooLarge:
            notes.append(f"[Attachment '{name}' is larger than the {_limit_mb(helper)} MB limit and was not downloaded.]")
            continue
        except TransferError as exc:
            logger.warning("[nextcloud-talk] Attachment download failed: %s", exc)
            notes.append(f"[Attachment '{name}' could not be downloaded.]")
            continue
        try:
            cached = await cache_media_bytes_async(data, filename=file["name"], mime_type=file["mimetype"])
        except ValueError:
            cached = None
        if cached is None:
            notes.append(f"[Attachment '{name}' could not be read.]")
            continue
        event.media_urls.append(cached.path)
        event.media_types.append(cached.media_type)
        event.media_filenames.append(name)
        event.media_text_inlined.append(False)
        if len(event.media_urls) == 1:
            event.message_type = _KIND_TO_TYPE.get(cached.kind, MessageType.DOCUMENT)
            if cached.kind == "audio" and file["name"].startswith(VOICE_PREFIX):
                event.message_type = MessageType.VOICE
        ext = os.path.splitext(file["name"])[1].lower()
        if (cached.kind == "document" and len(data) <= INLINE_TEXT_LIMIT and not text.startswith("/")
                and (ext in _TEXT_EXTS or file["mimetype"].startswith("text/"))):
            try:
                inlined.append(f"[Content of {name}]:\n{data.decode('utf-8')}")
                event.media_text_inlined[-1] = True
            except UnicodeDecodeError:
                pass
    event.text = "\n\n".join(part for part in (*inlined, text, *notes) if part)
    return event


class MediaSendMixin:
    """Native media sends. Without a helper account, or when nothing reached the
    room, the base class posts its standard "couldn't deliver" notice."""

    async def _share_file(self, chat_id, path, kind, *, caption=None, reply_to=None, name=None, voice=False):
        try:
            room = room_token(chat_id)
            reply = positive_id(reply_to) if reply_to is not None else None
        except ValueError:
            return self._failure("Invalid Nextcloud Talk media target", "not_sent")
        caption = caption.strip() if isinstance(caption, str) and caption.strip() else None
        try:
            share_id = await self._files.upload_and_share(room, path, name=name, caption=caption,
                                                          reply_to=reply, voice=voice)
        except (TransferError, OSError) as exc:
            logger.warning("[nextcloud-talk] %s upload failed: %s", kind,
                           exc if isinstance(exc, TransferError) else "file unreadable")
            state = "unknown" if isinstance(exc, Unconfirmed) else "not_sent"
            return self._failure(f"Nextcloud Talk {kind} upload failed", state)
        return SendResult(success=True, message_id=None,
                          raw_response={"delivery_state": "confirmed", "share_id": share_id})

    async def _native_or_notice(self, notice, chat_id, path, kind, **kwargs):
        if self._files is None:
            return await notice()
        result = await self._share_file(chat_id, path, kind, **kwargs)
        if not result.success and result.raw_response.get("delivery_state") == "not_sent":
            return await notice()
        return result

    async def send_image_file(self, chat_id, image_path, caption=None, reply_to=None, metadata=None, **kwargs):
        base = super()
        return await self._native_or_notice(
            lambda: base.send_image_file(chat_id, image_path, caption, reply_to, metadata=metadata),
            chat_id, image_path, "image", caption=caption, reply_to=reply_to)

    async def send_document(self, chat_id, file_path, caption=None, file_name=None, reply_to=None,
                            metadata=None, **kwargs):
        base = super()
        return await self._native_or_notice(
            lambda: base.send_document(chat_id, file_path, caption, file_name, reply_to, metadata=metadata),
            chat_id, file_path, "document", caption=caption, reply_to=reply_to, name=file_name)

    async def send_voice(self, chat_id, audio_path, caption=None, reply_to=None, metadata=None, **kwargs):
        base = super()
        notice = lambda: base.send_voice(chat_id, audio_path, caption, reply_to, metadata=metadata)  # noqa: E731
        if self._files is None:
            return await notice()
        path, tmp, voice = await talk_voice_file(audio_path)
        try:
            return await self._native_or_notice(notice, chat_id, path, "voice", caption=caption,
                                                reply_to=reply_to, voice=voice)
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)

    async def send_video(self, chat_id, video_path, caption=None, reply_to=None, metadata=None, **kwargs):
        base = super()
        return await self._native_or_notice(
            lambda: base.send_video(chat_id, video_path, caption, reply_to, metadata=metadata),
            chat_id, video_path, "video", caption=caption, reply_to=reply_to)

    async def send_image(self, chat_id, image_url, caption=None, reply_to=None, metadata=None):
        """Fetch a remote image (Hermes' SSRF-checked downloader) and share it; else post the link."""
        if self._files is not None and isinstance(image_url, str) and image_url.lower().startswith(("https://", "http://")):
            from gateway.platforms import base as base_module
            ext = os.path.splitext(image_url.split("?", 1)[0])[1].lower()
            try:
                path = await base_module.cache_image_from_url(
                    image_url, ext=ext if ext in {".jpg", ".jpeg", ".png", ".gif", ".webp"} else ".jpg")
            except Exception:
                logger.warning("[nextcloud-talk] Remote image fetch failed; posting the link")
            else:
                result = await self._share_file(chat_id, path, "image", caption=caption, reply_to=reply_to)
                if result.success or result.raw_response.get("delivery_state") != "not_sent":
                    return result
        return await super().send_image(chat_id, image_url, caption, reply_to, metadata=metadata)
