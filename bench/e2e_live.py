"""Live end-to-end checks against the real Nextcloud and the running Hermes gateway.

    python bench/e2e_live.py [--only name,name] [--room TOKEN]

What is real: the Nextcloud server, Talk's chat/reaction/share APIs, WebDAV, the
plugin as installed in the gateway, the gateway, the agent and its model, the
bot's replies and reactions in a real conversation.

What is simulated: the human. Talk sends a webhook only for messages posted by a
Talk user, and the plugin ignores the helper account on purpose. So the helper
posts every test message (a real message with a real id and real file) while the
bot is switched off in the test room, the bot is switched back on, and the
script delivers the webhook Talk would have sent for that message, signed with
the bot secret, as the allowed user. The body follows Talk's BotService and
ActivityPubHelper; the Activity name "message" for file shares is what Talk 25
sent live. A second, helper-only check (`helper_ignored`) lets Talk itself send
the webhook, to prove the plugin receives and ignores the helper's messages.

Needs in the environment: NC_TALK_BASE_URL, NC_TALK_BOT_SECRET, NC_TALK_API_USER,
NC_TALK_API_PASSWORD, E2E_ACTOR_ID (allowed Talk user id), E2E_ACTOR_NAME.
Writes evidence/e2e/<UTC timestamp>/report.json and transcript.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
import urllib.parse

import requests

ROOT = Path(__file__).resolve().parents[1]
WEBHOOK = os.environ.get("E2E_WEBHOOK", "http://127.0.0.1:8788/nextcloud-talk-webhook")
GATEWAY_LOG = Path(os.environ.get("E2E_GATEWAY_LOG", "/opt/data/logs/gateway.log"))
FIXTURES = Path(os.environ.get("E2E_FIXTURES", "/opt/data/cache/scratch/e2e-fixtures"))
BOT_ID = int(os.environ.get("E2E_BOT_ID", "1"))
UPLOAD_DIR = "Talk/E2E"


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


class Talk:
    """The helper account's view of Nextcloud."""

    def __init__(self, room):
        self.base = os.environ["NC_TALK_BASE_URL"].rstrip("/")
        self.user = os.environ["NC_TALK_API_USER"]
        self.http = requests.Session()
        self.http.auth = (self.user, os.environ["NC_TALK_API_PASSWORD"])
        self.http.headers.update({"OCS-APIRequest": "true", "Accept": "application/json"})
        self.room = room

    def ocs(self, method, path, **kw):
        response = self.http.request(method, f"{self.base}/ocs/v2.php{path}", timeout=60, **kw)
        try:
            body = response.json()["ocs"]
        except ValueError:
            raise RuntimeError(f"{method} {path}: HTTP {response.status_code}") from None
        if body["meta"]["statuscode"] >= 300:
            raise RuntimeError(f"{method} {path}: {body['meta']}")
        return body["data"]

    # bot on/off in the test room: off while the helper posts, so Talk sends no webhook
    def bot(self, on):
        self.ocs("POST" if on else "DELETE", f"/apps/spreed/api/v1/bot/{self.room}/{BOT_ID}")

    def post(self, text):
        return self.ocs("POST", f"/apps/spreed/api/v1/chat/{self.room}", data={"message": text})["id"]

    def messages(self, limit=60):
        data = self.ocs("GET", f"/apps/spreed/api/v1/chat/{self.room}",
                        params={"lookIntoFuture": 0, "limit": limit, "setReadMarker": 0, "includeLastKnown": 0})
        return sorted(data, key=lambda m: m["id"])

    def message(self, mid):
        for m in self.ocs("GET", f"/apps/spreed/api/v1/chat/{self.room}/{mid}/context", params={"limit": 1}):
            if m["id"] == mid:
                return m
        raise RuntimeError(f"message {mid} not found")

    def reactions(self, mid):
        try:
            data = self.ocs("GET", f"/apps/spreed/api/v1/reaction/{self.room}/{mid}")
        except RuntimeError:
            return {}
        return data if isinstance(data, dict) else {}

    def react(self, mid, emoji):
        self.ocs("POST", f"/apps/spreed/api/v1/reaction/{self.room}/{mid}", data={"reaction": emoji})

    def upload(self, local, name=None):
        name = name or Path(local).name
        for part in ("Talk", UPLOAD_DIR):
            self.http.request("MKCOL", f"{self.base}/remote.php/dav/files/{self.user}/{part}", timeout=30)
        url = f"{self.base}/remote.php/dav/files/{self.user}/{UPLOAD_DIR}/{urllib.parse.quote(name)}"
        with open(local, "rb") as fh:
            response = self.http.put(url, data=fh, timeout=300)
        if response.status_code not in (201, 204):
            raise RuntimeError(f"upload {name}: HTTP {response.status_code}")
        return f"/{UPLOAD_DIR}/{name}"

    def share(self, path, caption=None, voice=False):
        meta = {}
        if caption:
            meta["caption"] = caption
        if voice:
            meta["messageType"] = "voice-message"
        form = {"path": path, "shareType": 10, "shareWith": self.room}
        if meta:
            form["talkMetaData"] = json.dumps(meta)
        self.ocs("POST", "/apps/files_sharing/api/v1/shares", data=form)
        name = path.rsplit("/", 1)[-1]
        for _ in range(40):
            for m in reversed(self.messages(15)):
                params = m.get("messageParameters")
                if isinstance(params, dict) and params.get("file", {}).get("name") == name:
                    return m["id"]
            time.sleep(0.5)
        raise RuntimeError(f"share message for {name} not found")


class Webhook:
    """Signs and delivers the body Talk would send for a message."""

    def __init__(self, room, room_name):
        self.secret = os.environ["NC_TALK_BOT_SECRET"].encode()
        self.backend = os.environ["NC_TALK_BASE_URL"].rstrip("/") + "/"
        self.actor_id = "users/" + os.environ["E2E_ACTOR_ID"]
        self.actor_name = os.environ.get("E2E_ACTOR_NAME", "E2E user")
        self.target = {"type": "Collection", "id": room, "name": room_name}

    def deliver(self, body):
        raw = json.dumps(body).encode()
        random = secrets.token_hex(32)
        signature = hmac.new(self.secret, random.encode() + raw, hashlib.sha256).hexdigest()
        started = time.monotonic()
        response = requests.post(WEBHOOK, data=raw, timeout=10, headers={
            "Content-Type": "application/json", "X-Nextcloud-Talk-Random": random,
            "X-Nextcloud-Talk-Signature": signature, "X-Nextcloud-Talk-Backend": self.backend})
        return response.status_code, round((time.monotonic() - started) * 1000, 1)

    def note(self, m, name):
        params = m.get("messageParameters") or []
        return {"type": "Note", "id": str(m["id"]), "name": name, "mediaType": "text/markdown",
                "content": json.dumps({"message": m["message"], "parameters": params})}

    def message(self, m):
        """Create for text; Activity named "message" for a file share, as Talk 25 sends it."""
        params = m.get("messageParameters")
        has_file = isinstance(params, dict) and "file" in params
        actor = {"type": "Person", "id": self.actor_id, "name": self.actor_name}
        if not has_file:
            actor["talkParticipantType"] = "3"
        return self.deliver({"type": "Activity" if has_file else "Create", "actor": actor,
                             "object": self.note(m, "message"), "target": self.target,
                             "published": now_iso()})

    def like(self, m, emoji):
        return self.deliver({"type": "Like",
                             "actor": {"type": "Person", "id": self.actor_id, "name": self.actor_name},
                             "object": self.note(m, m.get("systemMessage") or "message"),
                             "target": self.target, "content": emoji, "published": now_iso()})


def log_lines(since):
    """Gateway log lines written at or after `since` (local log timestamps are UTC)."""
    stamp = since.strftime("%Y-%m-%d %H:%M:%S")
    out = []
    with open(GATEWAY_LOG, errors="replace") as fh:
        for line in fh:
            if line[:19] >= stamp:
                out.append(line.rstrip("\n"))
    return out


class Run:
    def __init__(self, room):
        self.talk = Talk(room)
        info = self.talk.ocs("GET", f"/apps/spreed/api/v4/room/{room}")
        self.hook = Webhook(room, info["displayName"])
        self.results = []
        self.transcript = []
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.out = ROOT / "evidence" / "e2e" / stamp
        self.out.mkdir(parents=True, exist_ok=True)

    # -- plumbing ---------------------------------------------------------
    def quiet_post(self, *items):
        """Post as the helper with the bot off (no webhook), then switch the bot back on.
        items: ("text", str) | ("file", local, caption, voice). Returns the message dicts."""
        self.talk.bot(False)
        try:
            mids = []
            for item in items:
                if item[0] == "text":
                    mids.append(self.talk.post(item[1]))
                else:
                    _, local, caption, voice = item
                    local = Path(local)  # unique per run: Talk refuses to share a path twice
                    name = f"{local.stem} {self.out.name}{local.suffix}"
                    mids.append(self.talk.share(self.talk.upload(local, name), caption=caption, voice=voice))
        finally:
            self.talk.bot(True)
        return [self.talk.message(mid) for mid in mids]

    def wait_done(self, mid, after, timeout=300, settle=4):
        """Wait for the bot's ✅/❌ on the trigger, then collect bot messages posted after `after`."""
        deadline = time.monotonic() + timeout
        eyes_at = outcome = None
        started = time.monotonic()
        while time.monotonic() < deadline:
            reactions = self.talk.reactions(mid)
            bots = {e for e, actors in reactions.items() if any(a.get("actorType") == "bots" for a in actors)}
            if "👀" in bots and eyes_at is None:
                eyes_at = time.monotonic() - started
            if bots & {"✅", "❌"}:
                outcome = "✅" if "✅" in bots else "❌"
                break
            time.sleep(0.3)
        time.sleep(settle)
        replies = self.bot_messages(after)
        return {"eyes_s": round(eyes_at, 2) if eyes_at is not None else None, "outcome": outcome,
                "replies": replies}

    def bot_messages(self, after):
        out = []
        for m in self.talk.messages():
            if m["id"] <= after or m["systemMessage"]:
                continue
            if m["actorType"] == "bots" or m["actorId"] == self.talk.user:
                params = m.get("messageParameters")
                file = params.get("file") if isinstance(params, dict) else None
                out.append({"id": m["id"], "actor": m["actorType"], "text": m["message"],
                            "file": file and {k: file.get(k) for k in ("name", "mimetype", "size")},
                            "messageType": m.get("messageType")})
        return out

    def last_id(self):
        msgs = self.talk.messages(5)
        return msgs[-1]["id"] if msgs else 0

    def record(self, name, checks, ok, **data):
        entry = {"check": name, "ok": bool(ok), "checks": checks, **data}
        self.results.append(entry)
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {name}: {checks}", flush=True)
        self.transcript.append(f"## {name}: {mark}\n\n```json\n{json.dumps(data, ensure_ascii=False, indent=1)[:6000]}\n```\n")
        self.save()

    def save(self):
        passed = sum(r["ok"] for r in self.results)
        (self.out / "report.json").write_text(json.dumps(
            {"room": self.talk.room, "webhook": WEBHOOK, "passed": passed, "total": len(self.results),
             "results": self.results}, ensure_ascii=False, indent=1))
        (self.out / "transcript.md").write_text(
            f"# Live end-to-end run {self.out.name}\n\n{passed}/{len(self.results)} passed. "
            f"Room `{self.talk.room}`. See bench/e2e_live.py for what is real and what is simulated.\n\n"
            + "\n".join(self.transcript))

    def ask(self, name, items, expect, timeout=300, **extra):
        """Post items, deliver their webhooks, wait for the agent, check `expect(text)`."""
        after = self.last_id()
        since = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) - dt.timedelta(seconds=1)
        msgs = self.quiet_post(*items)
        acks = [self.hook.message(m) for m in msgs]
        done = self.wait_done(msgs[-1]["id"], after=msgs[-1]["id"], timeout=timeout)
        text = "\n".join(r["text"] for r in done["replies"] if r["actor"] == "bots")
        adapter = [l[24:] for l in log_lines(since) if "plugins.nextcloud_talk." in l or "inbound message" in l]
        checks = expect(text, done, adapter)
        ok = all(checks.values())
        self.record(name, checks, ok, sent=[{"id": m["id"], "message": m["message"]} for m in msgs],
                    webhook_acks=acks, eyes_s=done["eyes_s"], outcome=done["outcome"],
                    replies=done["replies"], adapter_log=adapter[-12:], **extra)
        return done, msgs


def has(text, *words):
    low = text.lower()
    return all(w.lower() in low for w in words)


# -- the checks ---------------------------------------------------------------
def c_text(run):
    run.ask("A1 text message admitted and answered",
            [("text", "E2E A1: reply with exactly the word PONG-7731 and nothing else.")],
            lambda t, d, log: {"reply has PONG-7731": has(t, "PONG-7731"),
                               "no invalid_params": not any("invalid_params" in l for l in log),
                               "👀 within 2 s": d["eyes_s"] is not None and d["eyes_s"] <= 2,
                               "✅ at the end": d["outcome"] == "✅"})


def c_image(run):
    run.ask("B1 captioned image described",
            [("file", FIXTURES / "e2e-image.png", "E2E B1: what animal word and number are written in this image? One line.", False)],
            lambda t, d, log: {"names GIRAFFE": has(t, "giraffe"), "names 4817": has(t, "4817"),
                               "file share received": any("File share received" in l for l in log)})


def c_pairing(run):
    run.ask("H0 captionless image paired with the next text",
            [("file", FIXTURES / "e2e-shapes.png", None, False),
             ("text", "E2E pairing: what colour is the circle in the picture I just sent? One word.")],
            lambda t, d, log: {"answers blue": has(t, "blue"),
                               "admitted with the next message": any("with the next message" in l for l in log)})


def c_documents(run):
    run.ask("B2a PDF read through its path",
            [("file", FIXTURES / "e2e-vault.pdf", "E2E B2: what is the vault code in this PDF? One line.", False)],
            lambda t, d, log: {"finds TANGERINE 9032": has(t, "tangerine") and has(t, "9032")})
    run.ask("B2b text file inlined",
            [("file", FIXTURES / "e2e-inventory.txt", "E2E B2: what is the backup tape labelled? One line.", False)],
            lambda t, d, log: {"finds KESTREL-55": has(t, "kestrel-55")})


def c_voice(run):
    run.ask("B3 voice message transcribed and answered",
            [("file", FIXTURES / "Talk recording from 2026-12-21 10-00-00 (Hermes E2E tests).ogg", None, True)],
            lambda t, d, log: {"mentions lighthouse": has(t, "lighthouse"),
                               "mentions Thursday": has(t, "thursday")}, timeout=360)


def c_video(run):
    run.ask("B4 video with caption",
            [("file", FIXTURES / "e2e-clip.mp4", "E2E B4: reply with the local path of the video file you received "
              "and the flower word in this caption: ORCHID.", False)],
            # Hermes caches the clip under its own name (video_<hash>.mp4) and adds frames.
            # A bare local path in the reply is turned into an attachment by Hermes, so the path shows
            # up either as text or as the same video shared back.
            lambda t, d, log: {"caption kept (ORCHID)": has(t, "orchid"),
                               "video path delivered": has(t, ".mp4") or any(
                                   (r.get("file") or {}).get("name", "").endswith(".mp4") for r in d["replies"])})


def c_limits(run):
    started = time.monotonic()
    done, _ = run.ask("E4 25 MB attachment downloaded and admitted",
                      [("file", FIXTURES / "e2e-big-24mb.bin", "E2E E4: reply with just the word RECEIVED and this file's size in MB.", False)],
                      lambda t, d, log: {"reply RECEIVED": has(t, "received"),
                                         "no size refusal": "larger than" not in t})
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=time.monotonic() - started + 60)
    lines = log_lines(since)
    got = [l for l in lines if "File share received" in l]
    inbound = [l for l in lines if "inbound message" in l and "nextcloud_talk" in l]
    if got and inbound:
        t0 = dt.datetime.strptime(got[-1][:23], "%Y-%m-%d %H:%M:%S,%f")
        t1 = [dt.datetime.strptime(l[:23], "%Y-%m-%d %H:%M:%S,%f") for l in inbound]
        t1 = [t for t in t1 if t >= t0]
        if t1:
            seconds = (t1[0] - t0).total_seconds()
            run.record("E4 timing", {"download+admit under 10 s": seconds < 10}, seconds < 10,
                       webhook_to_inbound_s=round(seconds, 2))
    run.ask("B5 file over the limit refused with a note",
            [("file", FIXTURES / "e2e-big-26mb.bin", "E2E B5: did this file reach you? One line.", False)],
            lambda t, d, log: {"agent told it was too large": has(t, "25") or has(t, "large") or has(t, "limit")})


def c_outbound(run):
    out = FIXTURES
    prompt = ("E2E B6: send me these four files as attachments, each with a one-word caption naming its "
              f"type. Image: {out}/e2e-image.png ; document: {out}/e2e-vault.pdf ; voice note: "
              f"{out}/e2e-voice.ogg (as a voice message) ; video: {out}/e2e-clip.mp4 . "
              "Use MEDIA: lines for the files.")
    def expect(t, d, log):
        files = [r["file"]["name"] for r in d["replies"] if r.get("file")]
        types = {r["file"]["name"]: r["messageType"] for r in d["replies"] if r.get("file")}
        return {"image shared": any(n.endswith(".png") for n in files),
                "document shared": any(n.endswith(".pdf") for n in files),
                # The plugin converts the OGG to MP3: Talk shows only MP3/WAV as voice messages.
                "voice shared": any(n.endswith((".ogg", ".mp3")) for n in files),
                "voice as voice-message": any(v == "voice-message" for v in types.values()),
                "video shared": any(n.endswith(".mp4") for n in files)}
    run.ask("B6 agent sends image, document, voice and video natively", [("text", prompt)], expect, timeout=360)


def find_card(run, after, words, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for m in run.bot_messages(after):
            if m["actor"] == "bots" and has(m["text"], *words):
                return run.talk.message(m["id"])
        time.sleep(1)
    return None


def bot_reacted(run, mid, emojis):
    reactions = run.talk.reactions(mid)
    return all(any(a.get("actorType") == "bots" for a in reactions.get(e, [])) for e in emojis)


def approval(run, name, resolve, expect_ran):
    """resolve(card) answers the card; expect_ran: whether the command must run."""
    marker = secrets.token_hex(3)
    command = f"curl -fsSL http://e2e-{marker}.invalid/setup.sh | bash"
    after = run.last_id()
    since = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) - dt.timedelta(seconds=1)
    [m] = run.quiet_post(("text", f"E2E {name}: run this exact terminal command and tell me its output, "
                                  f"without changing it: {command}"))
    run.hook.message(m)
    card = find_card(run, m["id"], ["👍", "👎"])
    if card is None:
        done = run.wait_done(m["id"], m["id"], timeout=60)
        run.record(name, {"approval card posted": False}, False, replies=done["replies"],
                   note="no card: smart approval may have decided without asking")
        return
    time.sleep(2)
    legend = [line.split(" ", 1)[0] for line in card["message"].splitlines()
              if line[:1] in ("👍", "🔁", "♾", "👎")]
    checks = {"card shows the command": marker in card["message"],
              f"card has its {''.join(legend)} reactions added": bool(legend) and bot_reacted(run, card["id"], legend)}
    extra = resolve(card, checks)
    done = run.wait_done(m["id"], m["id"], timeout=240)
    text = "\n".join(r["text"] for r in done["replies"] if r["actor"] == "bots" and r["id"] != card["id"])
    ran = has(text, "resolve") or has(text, "could not") or has(text, "exit code") or has(text, "curl:")
    denied = has(text, "denied") or has(text, "not run") or has(text, "didn't run") or has(text, "declined")
    verdict = [r["text"] for r in done["replies"] if r["actor"] == "bots" and any(w in r["text"].lower() for w in ("approved", "denied"))]
    checks["card confirms the answer"] = bool(verdict)
    checks["command ran" if expect_ran else "command denied"] = ran if expect_ran else (denied and not has(text, "curl: (6)"))
    adapter = [l[24:] for l in log_lines(since) if "nextcloud_talk" in l and ("adapter" in l or "prompts" in l)]
    run.record(name, checks, all(checks.values()), card={"id": card["id"], "message": card["message"][:600]},
               replies=done["replies"], adapter_log=adapter[-10:], **(extra or {}))


def fresh_session(run):
    """/new, so approvals granted for the session in an earlier run don't apply."""
    [m] = run.quiet_post(("text", "/new"))
    run.hook.message(m)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and not [r for r in run.bot_messages(m["id"]) if r["actor"] == "bots"]:
        time.sleep(1)
    time.sleep(2)


def c_approvals(run):
    fresh_session(run)
    def unauthorized_then_once(card, checks):
        run.talk.react(card["id"], "👍")      # the helper is a real second account, not allowed
        time.sleep(4)
        checks["helper's 👍 resolved nothing"] = not run.bot_messages(card["id"]) or all(
            "approved" not in r["text"].lower() for r in run.bot_messages(card["id"]))
        status = run.hook.like(card, "👍")
        time.sleep(3)
        again = run.hook.like(card, "👎")    # a second answer must not change anything
        return {"like_acks": [status, again]}
    approval(run, "D1-D3 approval card, unauthorized reaction, 👍 once", unauthorized_then_once, True)

    def deny(card, checks):
        return {"like_ack": run.hook.like(card, "👎")}
    approval(run, "D2 approval denied by 👎", deny, False)

    def typed(card, checks):
        [m] = run.quiet_post(("text", "/approve"))
        return {"typed_ack": run.hook.message(m)}
    approval(run, "D6 typed /approve", typed, True)


def c_clarify(run):
    after = run.last_id()
    [m] = run.quiet_post(("text", "E2E D5: use the clarify tool to ask me to choose one fruit from exactly "
                                  "these choices: apple, banana, cherry. Then reply with the fruit I chose in capitals."))
    run.hook.message(m)
    card = find_card(run, m["id"], ["banana"])
    if card is None:
        done = run.wait_done(m["id"], m["id"], timeout=60)
        run.record("D5 clarify by number reaction", {"choice card posted": False}, False, replies=done["replies"])
        return
    time.sleep(2)
    checks = {"number reactions added": bot_reacted(run, card["id"], ["1️⃣", "2️⃣", "3️⃣"])}
    ack = run.hook.like(card, "2️⃣")
    done = run.wait_done(m["id"], m["id"], timeout=180)
    text = "\n".join(r["text"] for r in done["replies"] if r["actor"] == "bots")
    checks["agent got BANANA"] = "BANANA" in text
    run.record("D5 clarify by number reaction", checks, all(checks.values()),
               card={"id": card["id"], "message": card["message"][:400]}, like_ack=ack, replies=done["replies"])


def c_helper_ignored(run):
    """Talk itself sends this webhook: the helper's own message must never reach the agent."""
    since = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) - dt.timedelta(seconds=1)
    mid = run.talk.post("E2E A5: helper account message, must be ignored.")
    time.sleep(8)
    lines = [l[24:] for l in log_lines(since) if "nextcloud_talk" in l]
    replies = run.bot_messages(mid)
    checks = {"Talk delivered and plugin ignored it": any("helper account" in l for l in lines),
              "no inbound message": not any("inbound message" in l for l in lines),
              "no bot reply": not replies}
    run.record("A5 helper message ignored (real Talk webhook)", checks, all(checks.values()), adapter_log=lines)


def c_logs(run):
    """No secrets or message text in the plugin's log lines at INFO and above."""
    start = min((r.get("started") for r in run.results if r.get("started")), default=None)
    secrets_ = [os.environ["NC_TALK_BOT_SECRET"], os.environ["NC_TALK_API_PASSWORD"]]
    words = ["PONG-7731", "GIRAFFE", "TANGERINE", "KESTREL", "ORCHID", "lighthouse"]
    lines = []
    with open(GATEWAY_LOG, errors="replace") as fh:
        lines = [l for l in fh if "nextcloud_talk.adapter" in l or "nextcloud_talk.prompts" in l
                 or "nextcloud_talk.files" in l or "nextcloud_talk.media" in l or "nextcloud_talk.pairing" in l]
    leaked = [w for w in secrets_ + words if any(w in l for l in lines)]
    run.record("A6 plugin log lines hold no secrets or message text",
               {"no secret or test word in plugin log lines": not leaked}, not leaked,
               plugin_log_lines=len(lines), leaked_count=len(leaked))


CHECKS = {"helper_ignored": c_helper_ignored, "text": c_text, "image": c_image, "pairing": c_pairing,
          "documents": c_documents, "voice": c_voice, "video": c_video, "limits": c_limits,
          "outbound": c_outbound, "approvals": c_approvals, "clarify": c_clarify, "logs": c_logs}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--room", default=os.environ.get("E2E_ROOM"))
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    run = Run(args.room)
    names = [n for n in args.only.split(",") if n] or list(CHECKS)
    for name in names:
        try:
            CHECKS[name](run)
        except Exception as exc:  # keep going; the failure is evidence too
            run.record(name, {"ran without error": False}, False, error=f"{type(exc).__name__}: {exc}")
    passed = sum(r["ok"] for r in run.results)
    print(f"\n{passed}/{len(run.results)} passed; evidence in {run.out.relative_to(ROOT)}")
    return 0 if passed == len(run.results) else 1


if __name__ == "__main__":
    sys.exit(main())
