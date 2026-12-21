"""Talk and OCS wire format: identifiers, envelopes, timestamps, XML."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import urlsplit


def room_token(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", value):
        raise ValueError("Invalid room token")
    return value


def positive_id(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("Invalid message id")
    text = str(value)
    if not re.fullmatch(r"[0-9]{1,32}", text) or int(text) <= 0:
        raise ValueError("Invalid message id")
    return text


def published_age(value):
    """Seconds since the signed ``published`` timestamp (negative when in the future)."""
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError("Invalid published timestamp")
    when = datetime.fromisoformat(value)
    if when.tzinfo is None:
        raise ValueError("Published timestamp lacks a timezone")
    return (datetime.now(timezone.utc) - when).total_seconds()


def origin(url):
    parts = urlsplit(url.strip())
    port = parts.port or {"http": 80, "https": 443}.get(parts.scheme)
    return parts.scheme.lower(), (parts.hostname or "").lower(), port, parts.path.rstrip("/")


_PLACEHOLDER = re.compile(r"\{([A-Za-z0-9_-]{1,64})\}")
_MENTIONS = {"user", "guest", "call", "user-group", "group", "email", "circle", "team", "federated_user"}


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


def ocs_envelope(payload):
    """The ``data`` of an OCS v1/v2 success envelope, whatever its type.
    Success is the OCS status code, never HTTP success alone."""
    if not isinstance(payload, dict) or not isinstance(payload.get("ocs"), dict):
        raise ValueError("Invalid OCS envelope")
    ocs = payload["ocs"]
    meta = ocs.get("meta")
    if not isinstance(meta, dict):
        raise ValueError("Missing OCS metadata")
    code = meta.get("statuscode")
    if type(code) not in (int, str) or str(code) not in {"100", "200", "201"} or meta.get("status") != "ok":
        raise ValueError("OCS did not acknowledge success")
    if "data" not in ocs:
        raise ValueError("Missing OCS data")
    return ocs["data"]


def ocs_data(payload):
    """Dict data of an OCS success envelope (JSON or XML). NC 32+ may send an
    empty ``data`` with no message id: success without an id."""
    data = ocs_envelope(payload)
    if data is None or data == []:
        return {}
    if not isinstance(data, dict):
        raise ValueError("Invalid OCS data")
    return data


def parse_xml(data):
    """Parse XML with DTDs (and so entity expansion) refused."""
    class NoDTD(ET.TreeBuilder):
        def doctype(self, name, pubid, system):
            raise ValueError("XML DTDs are forbidden")

    try:
        return ET.fromstring(data, parser=ET.XMLParser(target=NoDTD()))
    except ET.ParseError as exc:
        raise ValueError("Malformed XML") from exc


def _xml_fields(element):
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


async def read_ocs(response, limit):
    """An OCS response body, JSON or XML, read up to ``limit`` bytes."""
    body = bytearray()
    async for chunk in response.content.iter_chunked(65536):
        body.extend(chunk)
        if len(body) > limit:
            raise ValueError("OCS response too large")
    if "xml" not in response.headers.get("Content-Type", "").lower():
        return json.loads(body)
    # NC 32 can return XML despite Accept: application/json. Reject DTDs at
    # the parser (also covers UTF-16), never expand entities.
    root = parse_xml(body)
    if root.tag != "ocs" or len(root.findall("meta")) != 1 or len(root.findall("data")) != 1:
        raise ValueError("Invalid OCS XML envelope")
    meta = _xml_fields(root.find("meta"))
    data = _xml_fields(root.find("data"))
    # XML scalars are strings, unlike JSON room metadata.
    if "type" in data:
        if data["type"] not in {"1", "2", "3", "4", "5", "6"}:
            raise ValueError("Invalid XML room type")
        data["type"] = int(data["type"])
    return {"ocs": {"meta": meta, "data": data}}
