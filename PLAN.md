# Plan for 0.3.0

Own fork of Cliff3c/hermes-nextcloud-talk 0.2.1 (MIT). The platform id stays `nextcloud_talk` and the
environment variable names stay the same, so existing sessions, the home channel and scheduled-job
delivery keep working after an upgrade.

## Work

### 1. Fix what is broken or risky in 0.2.1

1. Hermes 1.0 refuses adapter metadata on every platform except WhatsApp, so 0.2.1 gets every message
   refused with `invalid_params (metadata)` (upstream issue #1). Stop sending it; the actor is already
   in `source.user_id`.
2. Replays are only blocked while the nonce cache (5 min) and event cache (1 h) remember a request.
   Nextcloud 34+ signs a `published` timestamp, so drop events older than 10 minutes or more than
   2 minutes ahead.
3. If `X-Nextcloud-Talk-Backend` is present it has to name the configured server.
4. Refuse to start when the helper password would travel over plain HTTP (loopback excepted). The
   listener keeps binding `0.0.0.0`: a reverse proxy reaches it over the internal Docker network and
   the port is not published.
5. Ignore messages from the helper account. Once it posts files, Talk sends them back as webhooks.

### 2. Attachments, the way the Telegram adapter does them

Talk bots can't read or post files. A normal Nextcloud user that is a member of the room (the helper,
with an app password) does the file work.

- Inbound. File shares arrive as `file_shared` system messages (`Activity`), with any caption as the
  message text and the file only in `parameters`. Talk waits 5 seconds for a webhook, so the plugin
  answers 200 at once and downloads in a bounded background task (32 pending, 4 at a time). The path
  comes from the message as the helper sees it (`chat/{token}/{id}/context`), with a WebDAV search by
  file id as the fallback. Files are cached with Hermes' `cache_media_bytes` and become one event:
  PHOTO, VIDEO, AUDIO, VOICE (Talk recordings) or DOCUMENT. Text files up to 100 KB are inlined.
  Mentions render as `@name`.
- Outbound. `send_image_file`, `send_document`, `send_voice`, `send_video`, `send_image` (URL) and
  `send_animation` upload to `Talk/Hermes/` and share into the room with caption, reply and the
  `voice-message` type. They show up as posted by the helper. A refused share deletes the upload. An
  unconfirmed one is left alone and not retried. Without a helper the standard notice goes out.
- Settings `NC_TALK_MAX_ATTACHMENT_MB` (25) and `NC_TALK_UPLOAD_FOLDER` (`Talk/Hermes`).

### 3. Showing that the agent is working

Bots have no typing indicator and can't edit messages, but they can react. 👀 goes on the user's
message when processing starts and is swapped for ✅ or ❌, or removed on /stop. This needs only the
`response` bot feature.

### 4. Approvals and choices by reaction

With the bot `reaction` feature (Talk 21+) the plugin receives the reactions people add.

- Exec approvals: the card lists 👍 once, 🔁 session, ♾️ always, 👎 deny and the bot adds those
  reactions. A tap goes to `approval.gate.resolve_gateway_approval_card` with the card's request id and
  the person who reacted, after the gateway allowlist and Hermes' approver rules agree.
- Clarify questions with up to 10 choices: 1️⃣ to 🔟. A typed answer still works.
- Slash confirmations: 👍 once, ♾️ always, 👎 cancel.
- Typed `/approve`, `/approve session`, `/approve always` and `/deny` keep working, also without the
  reaction feature. A card answers its own request once, then says what happened.

### 5. Tests

Offline suite against a fake Nextcloud on loopback; any other network access fails the test. Then a
live run on the real server in a separate test conversation.

### 6. Deployment

Back up the installed plugin, install the new one, restart the gateway at an agreed time, run the live
checks. Rollback is restoring the backup and restarting.

### 7. A private Hermes conversation per allowed user (0.4.0)

Talk bots can't be one side of a one-to-one chat, and setting a conversation up by hand (create it,
enable the bot, add the helper) is more than most people will do. The helper account does it instead.

- When an allowed user asks for it, for example `/hermes-room` in any conversation with the bot, the
  helper creates a conversation named "Hermes", invites the user, enables the bot in it and stays in
  it for attachments. The user ends up with a ready private chat, still on signed bot webhooks.
- Only users the gateway allowlist admits get a room. Anyone else gets a short refusal. Hermes has one
  owner, so the default is the owner alone.
- Asking again returns the existing room instead of making a second one.
- Needs the helper to be allowed to create conversations and to be a moderator of them (the creator
  is), and bot enabling by moderators (Talk 17.1+).

### 8. Publishing in the Hermes plugin catalog

- `hermes plugins validate plugin/` passes. Its one warning: two private Hermes imports in
  `prompts.py` (`gateway.platforms.helpers._sender_may_use_bot`,
  `gateway.platforms.base_exec_approval.approval_timeout_seconds`). Replace each with a documented
  plugin API, or open a Hermes issue asking for that API and keep a fallback.
- Install from the repo is `hermes plugins install Robertishimwe/hermes-nextcloud-talk#plugin`
  (checked into a scratch Hermes home). Move the live install to it so `hermes plugins update` works.
- Submit only after sections A to G are done.

Not planned: a Nextcloud App Store listing. The store takes PHP apps that run inside Nextcloud; this
runs in Hermes. A companion Nextcloud app (bot registration without `occ`, a "Chat with Hermes"
button) is a separate project, worth it only once the plugin has users. A "Hermes as a regular user"
mode, for setups with no public webhook URL, may come later as an option, not as the default.

## Definition of done

A box is checked only with proof saved under `evidence/`: command output, a log line or a Talk
screenshot. "offline" means proven by the test suite; the live part is still open.

### A. Bugs and security
- [ ] A1 A plain text message is admitted on Hermes 1.0.8, no `invalid_params (metadata)` in the log. (offline)
- [ ] A2 A signed webhook with `published` older than 10 min, or more than 2 min ahead, gets 200 and is not admitted. (offline)
- [ ] A3 A webhook whose `X-Nextcloud-Talk-Backend` names another server gets 401. (offline; live address checked: matches)
- [ ] A4 Startup fails with a clear error for an `http://` base URL with helper credentials, loopback excepted. (offline)
- [ ] A5 Messages from the helper account never reach the agent. (offline)
- [ ] A6 No secret, signature, password or message text in logs at INFO and above, checked on a live log. (offline)

### B. Attachments
- [ ] B1 An image sent in Talk is described correctly by the agent.
- [ ] B2 A PDF and a .txt are read: the text inlined, the PDF through its path.
- [ ] B3 A Talk voice message is transcribed and answered.
- [ ] B4 A video with a caption: caption kept, video path delivered.
- [ ] B5 A file over the limit gives a clear note and is not downloaded. (offline)
- [ ] B6 An image, document, voice note and video from the agent appear natively in Talk with caption. (helper path checked live)
- [ ] B7 A failed upload shows the "couldn't deliver" notice; an unconfirmed share is not posted again. (offline)
- [ ] B8 Path traversal and file ids from other rooms can't fetch anything. (offline)

### C. Working indicator
- [ ] C1 👀 appears within 2 s of sending, 10 out of 10 times.
- [ ] C2 👀 becomes ✅ on success and ❌ on failure; /stop leaves no 👀. (offline)

### D. Approvals and choices
- [ ] D1 A dangerous command posts a card with the command, the reason and 👍 🔁 ♾️ 👎 already added.
- [ ] D2 Each reaction resolves its choice exactly once and the command runs or is denied. (offline)
- [ ] D3 A reaction from someone not allowed resolves nothing, also tried live with a second account. (offline)
- [ ] D4 A reaction on an expired or answered card resolves nothing. (offline)
- [ ] D5 Clarify works by number reaction and by typed text; the /reload mcp confirmation works. (offline)
- [ ] D6 Typed /approve, /approve session, /approve always and /deny still work.

### E. Benchmarks (`bench/`, results in `evidence/bench.json`)
- [ ] E1 Ack latency for text and attachment webhooks: p50 < 20 ms and p99 < 100 ms with 2000 signed
      requests, 50 at a time. Measured p50 23 ms (0.2.1: 22.6 ms), p99 39 ms. Serial p50 0.55 ms. The
      p50 target mostly measures queueing in a one-process bench; see the note below.
- [x] E2 Forged-signature rejection at 2000 req/s or more. Measured 2607 req/s.
- [x] E3 RSS grows less than 20 MB over 50 000 unique requests. Measured 7.2 MB; caches stop at 4096.
- [ ] E4 A 25 MB attachment is downloaded and admitted in under 10 s from the real server.
- [ ] E5 First 👀 shows up live within 2 s for 95% of 10 messages.
- [x] E6 No regression against 0.2.1 on E1 and E2 beyond run-to-run noise (3%). Medians of 6 runs:
      -1% throughput, +2% p50, +1% rejection rate.

Note on E1: with 50 requests in flight and about 0.5 ms of work each, a request waits for the 49
ahead of it, so p50 lands near 23 ms for both versions. Proposed replacement: serial p50 under 2 ms
and p99 under 100 ms at 50 concurrent. Not changed until agreed.

### F. Code quality
- [x] F1 Offline suite green on Hermes 1.0.8, branch coverage 90% or more per module. Measured 94% overall, lowest module 91%.
- [ ] F2 Every new behaviour has a test that failed before the change.
- [ ] F3 Full code review done; every finding fixed or declined with a written reason.
- [x] F4 No file over 600 lines; transport, protocol, files, media and reactions in separate modules.
- [ ] F5 README and CHANGES in plain language; setup steps verified by following them.

### H. Private conversations and catalog
- [ ] H1 `/hermes-room` from an allowed user creates one "Hermes" conversation with the user, the bot
      and the helper; asking again returns the same room. (live)
- [ ] H2 A user outside the allowlist gets a refusal and no room. (offline and live, second account)
- [ ] H3 `hermes plugins validate plugin/` passes with no warnings.
- [ ] H4 A fresh `hermes plugins install …#plugin` on a clean Hermes home works by following the README.
- [ ] H5 The live install is tracked (`hermes plugins show` lists the repo as its source) and
      `hermes plugins check-updates` sees new commits.

### G. Deployment
- [ ] G1 Backup of the installed plugin exists and a rollback was rehearsed once.
- [ ] G2 Live checks in a test conversation pass before the main conversation relies on it.
- [ ] G3 24 h without adapter errors in the gateway log after the switch.

## Needed from the server owner
- Helper account with an app password, member of each conversation. Done.
- Bot features webhook, response and reaction:
  `occ talk:bot:state <bot-id> 1 -f webhook -f response -f reaction`.
- A test conversation with the bot and the helper in it.
