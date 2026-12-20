# hermes-nctalk — plan (v0.3.0)

Own Python platform plugin for Hermes, forked from Cliff3c/hermes-nextcloud-talk 0.2.1 (MIT).
Platform id stays `nextcloud_talk` so existing sessions, env vars and cron delivery keep working.

## Phase 1 — fix existing problems
1. **Metadata refusal (upstream issue #1)**: never set `MessageEvent.metadata` (Hermes native admission
   refuses it for non-WhatsApp platforms). Actor id already lives in `source.user_id`. Update test.
2. **Replay window**: inbound replays are only blocked for 5 min (nonce) / 1 h (event id). The signed body
   carries `published` (ISO-8601): reject events older than 10 min or >2 min in the future.
3. **Backend pinning**: if `X-Nextcloud-Talk-Backend` is present, it must match `NC_TALK_BASE_URL`.
4. **Transport safety**: refuse plain-HTTP `NC_TALK_BASE_URL` (except loopback) when helper-account
   credentials are configured. The listener default stays `0.0.0.0`: in the target setup a reverse
   proxy reaches the container over the internal Docker network, and the port is never published.
5. **Self-loop**: messages from the helper account (`users/<helper>`) are ignored — required once the
   helper posts files.

## Phase 2 — attachments (Telegram parity)
Talk bots cannot read or upload files, so a dedicated **helper account** (room member, app password) does it.
- **Inbound**: files/images/voice shared in Talk → rich-object `{file}` params parsed → downloaded via
  room-scoped chat-context lookup (fallback: WebDAV SEARCH by file id) → cached with Hermes
  `cache_media_bytes` → `media_urls`/`media_types` (PHOTO/VIDEO/AUDIO/VOICE/DOCUMENT), small text files
  inlined. Captions kept; mentions rendered as `@name`.
- **5-second webhook limit**: Talk aborts bot webhooks after 5 s, so media messages are acknowledged
  immediately and downloaded/admitted in a bounded background task (max 32 pending, 4 concurrent).
- **Outbound**: `send_image_file/send_document/send_voice/send_video/send_image(URL)/send_animation` →
  WebDAV upload to `Talk/Hermes/` → share into room (shareType 10) with caption, replyTo,
  `voice-message` type. Appears as posted by the helper account (Talk limitation). Upload failure →
  Hermes' standard "couldn't deliver" notice; uncertain share → no blind retry.
- Limits: `NC_TALK_MAX_ATTACHMENT_MB` (default 25), `NC_TALK_UPLOAD_FOLDER` (default `Talk/Hermes`).

## Phase 3 — "is it working?" feedback
Talk bots have no typing-indicator API (typing is signaling-only, for logged-in clients), and bots
cannot edit messages. Use the Hermes base reaction-ack hook with the bot reaction API:
- 👀 on the user's message when processing starts → replaced with ✅ (done) or ❌ (failed).
- Requires bot feature `response` (bot sends) — check with `occ talk:bot:list`.
- Optional: Hermes tool-progress messages (`display.tool_progress`) for long tasks.

## Phase 3b — approvals and choices from Talk
Talk bots cannot show buttons, but they can receive reaction webhooks (bot feature `reaction`, Talk 21+).
- **Exec approvals** (`_send_exec_approval_prompt`): post the card with command + reason and the options
  as emoji: 👍 once · 🔁 this session · ♾️ always · 👎 deny. The bot pre-adds the four reactions so the
  user just taps one. A reaction webhook on that message → `approval.gate.resolve_gateway_approval_card`
  with the card's `request_id` and the reacting actor (Hermes' own `may_answer` authorization check:
  only allowed users can approve; deny-only and expiry rules are enforced by Hermes).
- **Clarify questions** (`send_clarify`): numbered choices with 1️⃣…🔟 reactions → `resolve_gateway_clarify`;
  free-text reply still works.
- **Slash confirmations** (`send_slash_confirm`, e.g. `/reload mcp`): 👍 once · ♾️ always · 👎 cancel.
- **Fallback**: typed `/approve`, `/approve session`, `/approve always`, `/deny` always work (also when the
  bot lacks the reaction feature). Card state tracked in a bounded TTL map (message id → request);
  a card answers only its own request, once; afterwards the bot posts the outcome.

## Phase 4 — tests
- Offline suite (existing 44 + new): file param validation, rendering, background admission, size
  limits, path traversal, helper self-loop, replay age, backend header, upload/share/rollback,
  voice metadata, reactions, fallbacks. Loopback-only fake Nextcloud.
- Live checklist on cloud.ishimwe.rw in a dedicated test room before switching production.

## Phase 5 — deployment
Backup `/opt/data/plugins/nextcloud-talk` → install new version → restart gateway in an agreed window →
live checklist → rollback = restore backup + restart.

## Definition of done (v0.3.0)
A box is checked only with proof saved under `evidence/`: command output, a log line or a Talk screenshot.

### A. Existing bugs and security
- [ ] A1 A plain text message is admitted on Hermes v1.0.8 (no `invalid_params (metadata)` in gateway.log).
- [ ] A2 A validly signed replay with `published` older than 10 min returns 200 and is not admitted; future >2 min likewise.
- [ ] A3 A request whose `X-Nextcloud-Talk-Backend` differs from `NC_TALK_BASE_URL` is rejected (401).
- [ ] A4 Startup fails with a clear error for `http://` base URL + helper credentials (loopback excepted).
- [ ] A5 Messages from the helper account never reach the agent (no reply loop), proven live.
- [ ] A6 No secret, signature, password or message body appears in logs at INFO+ (grep of a live log).

### B. Attachments (Telegram parity)
- [ ] B1 Inbound image → agent describes it correctly (live).
- [ ] B2 Inbound PDF and a .txt → agent reads contents (txt inlined, pdf via path) (live).
- [ ] B3 Inbound Talk voice message → transcribed and answered (live).
- [ ] B4 Inbound video and caption → caption kept, video path delivered (live).
- [ ] B5 Attachment over the size limit → user sees a clear note, nothing downloaded.
- [ ] B6 Outbound image, document, voice note and video appear natively in Talk with caption (live).
- [ ] B7 Outbound failure → user sees the "couldn't deliver" notice; uncertain share is not re-posted.
- [ ] B8 Path traversal / foreign-room file ids cannot fetch files outside the message's room (tests).

### C. Working indicator
- [ ] C1 👀 appears on the user's message within 2 s of sending (live, 10 tries, all pass).
- [ ] C2 👀 is replaced by ✅ on success and ❌ on failure; cancelled (/stop) leaves no stale 👀.

### D. Approvals and choices
- [ ] D1 Dangerous command → card with command, reason and 👍 🔁 ♾️ 👎 pre-added (live).
- [ ] D2 Each reaction resolves the matching choice exactly once; the command runs / is denied accordingly (live).
- [ ] D3 A reaction from an unauthorized user resolves nothing (test + live with a second account).
- [ ] D4 A reaction on an expired or already-answered card resolves nothing.
- [ ] D5 Clarify with choices works by number reaction and by typed text; /reload mcp confirm works.
- [ ] D6 Typed /approve, /approve session, /approve always, /deny still work.

### E. Benchmarks (measured, scripts in `bench/`, results in `evidence/bench.json`)
- [ ] E1 Webhook ack latency (text and media): p50 < 20 ms, p99 < 100 ms over 2 000 signed requests,
      50 concurrent, on this host. Hard ceiling: never close to Talk's 5 s timeout.
- [ ] E2 Signature + replay rejection throughput ≥ 2 000 req/s (cheap rejection under flood).
- [ ] E3 Memory stays bounded: RSS growth < 20 MB after 50 000 unique requests (caches capped).
- [ ] E4 25 MB attachment downloaded and admitted in < 10 s against the real server.
- [ ] E5 Time to first 👀 live: p95 < 2 s over 10 messages.
- [ ] E6 No regression vs baseline 0.2.1 on E1/E2 (same script run on both).

### F. Code quality
- [ ] F1 Full offline suite green on Hermes v1.0.8; line coverage ≥ 90 % for adapter.py and files.py.
- [ ] F2 Every new behaviour has a test that failed before the change (TDD).
- [ ] F3 Full code review done; every finding fixed or declined with a written reason.
- [ ] F4 No file > 600 lines; adapter split by concern (transport, files, reactions/approvals).
- [ ] F5 README and CHANGES rewritten in plain language; setup steps verified by following them.

### G. Deployment
- [ ] G1 Backup of current plugin exists and rollback tested once (restore + restart + message works).
- [ ] G2 New plugin live in the test room, full A–E live checks pass, then switched for 5vf2wp3u.
- [ ] G3 24 h with no adapter errors in gateway.log after switch.
- [ ] G4 Skill `nextcloud-talk-plugin` written with the pitfalls learned.

## Prerequisites (user)
- Create helper account (e.g. `hermes-files`), app password, add it to the Talk rooms.
- Set `NC_TALK_API_USER` / `NC_TALK_API_PASSWORD` in the Hermes env (not via chat).
- Confirm the bot has webhook + response + reaction features (flags 1+2+8 = 11); enable with
  `occ talk:bot:state <bot-id> 1 -f webhook -f response -f reaction` if needed.
