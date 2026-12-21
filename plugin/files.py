"""File transfer through the helper account.

Talk bots can neither read nor post files. A normal Nextcloud user that is a
member of the room does it: WebDAV for the bytes, the files_sharing API to
post an upload into the room.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import time
from urllib.parse import quote, unquote, urlsplit

from aiohttp import BasicAuth, ClientError, ClientTimeout

from .protocol import ocs_data, ocs_envelope, parse_xml, positive_id, read_ocs

TRANSFER_TIMEOUT = ClientTimeout(total=120, connect=5, sock_connect=5, sock_read=30)
MAX_FILES_PER_MESSAGE = 10
_UNSAFE_NAME = re.compile(r"[^\w.\- ]")
_NETWORK_ERRORS = (ClientError, asyncio.TimeoutError)


class TransferError(Exception):
    """Controlled failure. The text never contains credentials, URLs or bodies."""


class TooLarge(TransferError):
    pass


class Unconfirmed(TransferError):
    """The request may have taken effect; never retry or undo it blindly."""


def safe_filename(name, default="file"):
    base = str(name or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = _UNSAFE_NAME.sub("_", base).strip(" .")
    return (base or default)[:120]


def file_parameter(value):
    """Validate one Talk ``file`` rich-object parameter."""
    if not isinstance(value, dict) or value.get("type") != "file":
        raise ValueError("Not a file parameter")
    file_id, name, mime, size = (value.get(k) for k in ("id", "name", "mimetype", "size"))
    if not isinstance(file_id, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", file_id):
        raise ValueError("Invalid file id")
    if not isinstance(name, str) or not 0 < len(name) <= 1024 or not isinstance(mime, str) or len(mime) > 255:
        raise ValueError("Invalid file metadata")
    if not isinstance(size, str) or not re.fullmatch(r"[0-9]{1,20}", size):
        raise ValueError("Invalid file size")
    return {"id": file_id, "name": name, "mimetype": mime.lower(), "size": int(size)}


def file_parameters(parameters):
    """All file parameters of a message, in a stable order. Callers download at
    most MAX_FILES_PER_MESSAGE of them."""
    if not isinstance(parameters, dict):
        return []
    return [file_parameter(value) for _, value in sorted(parameters.items())
            if isinstance(value, dict) and value.get("type") == "file"]


def clean_relative_path(path):
    if not isinstance(path, str) or "\x00" in path:
        raise TransferError("unsafe path")
    parts = [p for p in path.split("/") if p]
    if not parts or any(p in {".", ".."} for p in parts):
        raise TransferError("unsafe path")
    return "/".join(parts)


class HelperFiles:
    """WebDAV and sharing calls as the helper account, on the adapter's session."""

    def __init__(self, adapter, user, password, *, upload_folder, max_bytes):
        self._adapter = adapter
        self.user = user
        self._auth = BasicAuth(user, password).encode()
        self.upload_folder = "/".join(p for p in str(upload_folder).split("/") if p not in {"", ".", ".."})
        self.max_bytes = max_bytes
        self._folder_ready = False
        self._folder_lock = asyncio.Lock()

    def _session(self):
        session = self._adapter._session
        if session is None or session.closed:
            raise TransferError("disconnected")
        return session

    def _headers(self, **extra):
        return {"Authorization": self._auth, **extra}

    def _ocs_headers(self):
        return self._headers(**{"OCS-APIRequest": "true", "Accept": "application/json"})

    @property
    def _dav_root(self):
        return f"/remote.php/dav/files/{quote(self.user, safe='')}"

    def _dav_url(self, rel_path):
        return (self._adapter._base_url + self._dav_root + "/"
                + "/".join(quote(p, safe="") for p in rel_path.split("/")))

    async def _read(self, response, limit):
        if response.content_length is not None and response.content_length > limit:
            raise TooLarge("too large")
        chunks, size = [], 0
        async for chunk in response.content.iter_chunked(65536):
            size += len(chunk)
            if size > limit:
                raise TooLarge("too large")
            chunks.append(chunk)
        return b"".join(chunks)  # one allocation; no growing buffer plus bytes() copy

    # -- download ------------------------------------------------------------
    async def _context_message(self, room, message_id):
        """The message as the helper sees it (room-scoped), or None."""
        url = (f"{self._adapter._base_url}/ocs/v2.php/apps/spreed/api/v1/chat/{quote(room, safe='')}"
               f"/{message_id}/context?limit=1&format=json")
        async with self._session().get(url, headers=self._ocs_headers(), allow_redirects=False,
                                       timeout=self._adapter._lookup_timeout) as response:
            if response.status != 200:
                return None
            messages = ocs_envelope(await read_ocs(response, self._adapter.MAX_BODY_BYTES))
        for message in messages if isinstance(messages, list) else []:
            if isinstance(message, dict) and str(message.get("id")) == str(message_id):
                return message
        return None

    async def find_by_reference(self, room, reference, attempts=3):
        """Id of the bot message posted with ``reference`` in ``room``, or None."""
        url = (f"{self._adapter._base_url}/ocs/v2.php/apps/spreed/api/v1/chat/{quote(room, safe='')}"
               "?lookIntoFuture=0&limit=5&setReadMarker=0&format=json")
        for attempt in range(attempts):
            try:
                async with self._session().get(url, headers=self._ocs_headers(), allow_redirects=False,
                                               timeout=self._adapter._lookup_timeout) as response:
                    if response.status == 200:
                        messages = ocs_envelope(await read_ocs(response, self._adapter.MAX_BODY_BYTES))
                        for message in messages if isinstance(messages, list) else []:
                            if (isinstance(message, dict) and message.get("referenceId") == reference
                                    and message.get("actorType") == "bots"):
                                return positive_id(message.get("id"))
            except (*_NETWORK_ERRORS, ValueError, UnicodeError, RecursionError):
                pass
            if attempt + 1 < attempts:
                await asyncio.sleep(0.3)
        return None

    async def message_files(self, room, message_id):
        """(message, parameters, files) of a file share as the helper sees it.

        Talk renders the webhook without a viewer, and that rendering can lose
        the file ("shared a file which is no longer available"). The helper's
        own view of the message is accurate."""
        try:
            message = await self._context_message(room, message_id)
            if message is None:
                return "", {}, []
            parameters = message.get("messageParameters")
            files = file_parameters(parameters)
        except (*_NETWORK_ERRORS, ValueError, UnicodeError, RecursionError):
            return "", {}, []
        text = message.get("message") if isinstance(message.get("message"), str) else ""
        return text, parameters, files

    async def _path_from_chat(self, room, message_id, file_id):
        """Where the helper sees the file, from the message itself (room-scoped)."""
        message = await self._context_message(room, message_id)
        params = message.get("messageParameters") if message else None
        for param in params.values() if isinstance(params, dict) else []:
            if isinstance(param, dict) and param.get("type") == "file" and param.get("id") == file_id:
                return param.get("path")
        return None

    async def _path_from_search(self, file_id):
        """Find the file by id inside the helper's own tree."""
        scope = "/files/" + self.user.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        body = ('<?xml version="1.0"?><d:searchrequest xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">'
                "<d:basicsearch><d:select><d:prop><oc:fileid/></d:prop></d:select>"
                f"<d:from><d:scope><d:href>{scope}</d:href><d:depth>infinity</d:depth></d:scope></d:from>"
                f"<d:where><d:eq><d:prop><oc:fileid/></d:prop><d:literal>{int(file_id)}</d:literal></d:eq></d:where>"
                "<d:limit><d:nresults>1</d:nresults></d:limit></d:basicsearch></d:searchrequest>")
        async with self._session().request(
                "SEARCH", self._adapter._base_url + "/remote.php/dav/", data=body.encode(), allow_redirects=False,
                headers=self._headers(**{"Content-Type": "text/xml; charset=utf-8"}),
                timeout=self._adapter._lookup_timeout) as response:
            if response.status != 207:
                return None
            root = parse_xml(await self._read(response, 1024 * 1024))
        # Hrefs may or may not quote the user name ("hermes@example.com"), so compare unquoted.
        prefix = unquote(urlsplit(self._adapter._base_url).path.rstrip("/") + self._dav_root + "/")
        for href in root.iter("{DAV:}href"):
            value = unquote((href.text or "").strip())
            if value.startswith(prefix):
                return value[len(prefix):]
        return None

    async def download(self, room, message_id, file):
        if file["size"] > self.max_bytes:
            raise TooLarge("too large")
        path = None
        try:
            path = await self._path_from_chat(room, message_id, file["id"])
        except (*_NETWORK_ERRORS, ValueError, UnicodeError, RecursionError):
            pass
        if not path:
            try:
                path = await self._path_from_search(file["id"])
            except (*_NETWORK_ERRORS, ValueError, UnicodeError) as exc:
                raise TransferError("lookup failed") from exc
        if not path:
            raise TransferError("file not visible to the helper account")
        url = self._dav_url(clean_relative_path(path))
        try:
            async with self._session().get(url, headers=self._headers(), allow_redirects=False,
                                           timeout=TRANSFER_TIMEOUT) as response:
                if response.status != 200:
                    raise TransferError(f"download HTTP {response.status}")
                return await self._read(response, self.max_bytes)
        except _NETWORK_ERRORS as exc:
            raise TransferError("download failed") from exc

    # -- upload --------------------------------------------------------------
    async def _ensure_folder(self):
        async with self._folder_lock:
            if self._folder_ready or not self.upload_folder:
                return
            parts = self.upload_folder.split("/")
            for depth in range(1, len(parts) + 1):
                async with self._session().request("MKCOL", self._dav_url("/".join(parts[:depth])),
                                                   headers=self._headers(), allow_redirects=False) as response:
                    if response.status not in {201, 405}:  # 405: already exists
                        raise TransferError(f"folder HTTP {response.status}")
            self._folder_ready = True

    async def _delete(self, rel_path):
        try:
            async with self._session().delete(self._dav_url(rel_path), headers=self._headers(),
                                              allow_redirects=False):
                pass
        except Exception:
            pass

    async def _put(self, rel, local_path):
        """Stream the file to WebDAV (never read whole into memory); the HTTP status."""
        with open(local_path, "rb") as handle:
            async with self._session().put(self._dav_url(rel), data=handle, allow_redirects=False,
                                           timeout=TRANSFER_TIMEOUT, headers=self._headers(
                                               **{"Content-Type": "application/octet-stream"})) as response:
                return response.status

    async def upload_and_share(self, room, local_path, *, name=None, caption=None, reply_to=None, voice=False):
        """Upload a local file and post it into the room. Returns the share id or None."""
        if not os.path.isfile(local_path):
            raise TransferError("not a regular file")
        size = os.path.getsize(local_path)
        if not size:
            raise TransferError("empty file")
        if size > self.max_bytes:
            raise TooLarge("too large")
        stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
        file_name = f"{stamp}-{secrets.token_hex(3)}-{safe_filename(name or os.path.basename(local_path))}"
        rel = f"{self.upload_folder}/{file_name}" if self.upload_folder else file_name
        try:
            await self._ensure_folder()
            status = await self._put(rel, local_path)
            if status in {404, 409} and self.upload_folder:  # the folder was removed since
                self._folder_ready = False
                await self._ensure_folder()
                status = await self._put(rel, local_path)
            if status not in {201, 204}:
                raise TransferError(f"upload HTTP {status}")
        except _NETWORK_ERRORS as exc:
            raise TransferError("upload failed") from exc

        meta = {}
        if caption:
            meta["caption"] = caption
        if reply_to is not None:
            meta["replyTo"] = int(reply_to)
        if voice:
            meta["messageType"] = "voice-message"
        form = {"shareType": "10", "shareWith": room, "path": "/" + rel}
        if meta:
            form["talkMetaData"] = json.dumps(meta)
        url = self._adapter._base_url + "/ocs/v2.php/apps/files_sharing/api/v1/shares?format=json"
        try:
            async with self._session().post(url, data=form, headers=self._ocs_headers(),
                                            allow_redirects=False) as response:
                status = response.status
                payload = await read_ocs(response, self._adapter.MAX_BODY_BYTES) if status == 200 else None
        except _NETWORK_ERRORS as exc:
            raise Unconfirmed("share unconfirmed") from exc  # it may exist: keep the file
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise Unconfirmed("share unconfirmed") from exc
        if status != 200:
            await self._delete(rel)
            raise TransferError(f"share HTTP {status}")
        try:
            share_id = ocs_data(payload).get("id")
        except ValueError as exc:
            raise Unconfirmed("share unconfirmed") from exc
        return str(share_id) if share_id is not None else None
