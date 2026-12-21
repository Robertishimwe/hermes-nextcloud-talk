# Changelog

## 0.3.0 (unreleased)

- Fix: inbound messages were refused by Hermes 1.0 with `invalid_params (metadata)`. Events no longer
  carry adapter metadata; the actor is in the source.
- Photos, documents, videos and voice messages in both directions through a helper account. Webhooks
  with attachments are acknowledged at once and the files fetched afterwards, because Talk waits only
  5 seconds. New settings `NC_TALK_UPLOAD_FOLDER` and `NC_TALK_MAX_ATTACHMENT_MB`.
- 👀 while the agent works, then ✅ or ❌.
- Exec approvals, clarify choices and slash confirmations answered with reactions. New setting
  `NC_TALK_REACTIONS`.
- An attachment sent without a caption waits 5 seconds for the sender's next text in the same room;
  both reach the agent as one message. With no text it goes on with a note asking the agent to infer
  the intent from the conversation, instead of Hermes' default "What do you see in this image?".
- Captionless file shares from Talk 25, sent as a system message named `message`, are no longer dropped.
- Each signed webhook that is accepted but not passed on is logged with its type and the reason.
- Mentions render as `@name` instead of `{mention-user1}`.
- Webhooks signed more than 10 minutes ago, or more than 2 minutes in the future, are dropped
  (Nextcloud 34+ sends the timestamp).
- A webhook naming another server in `X-Nextcloud-Talk-Backend` is rejected.
- The plugin refuses to start when helper credentials would go over plain HTTP.
- Messages from the helper account are ignored, so the bot never answers its own uploads.
- Approval, clarify and confirmation cards now get their reactions on Talk 25. The bot endpoint returns
  no message id, so each message carries a random `referenceId` and the helper looks the card up by it.
- Voice notes from the agent in formats other than MP3 or WAV are converted with ffmpeg, so Talk shows
  them as voice messages instead of plain audio files.
- Reactions are checked with the gateway's allowlist callback (the one Hermes uses for button taps) and
  fail closed. The plugin no longer imports private Hermes helpers.
- New settings `NC_TALK_ALLOWED_USERS` and `NC_TALK_ALLOW_ALL_USERS`, a per-platform allowlist like the
  built-in adapters have. `GATEWAY_ALLOWED_USERS` keeps working.
- Voice notes are converted only from local files with a known audio extension, and ffmpeg may read
  only that file. A stuck or cancelled conversion leaves no process or temporary folder behind; when
  ffmpeg cannot start, the note goes out as a plain audio file.
- `NC_TALK_MAX_ATTACHMENT_MB` now accepts 1 to 100. Uploads are streamed from disk instead of being
  read into memory first.
- Shutting down while an attachment is still downloading no longer hands a half-finished message to
  the agent.
- A conversation the helper account cannot see (403/404) no longer pauses room lookups for every other
  conversation.
- A message with more than 10 attachments is no longer rejected: the first 10 are fetched and the agent
  is told how many were left out.
- Mentions in a caption read through the helper account render as `@name`, like in ordinary messages.
- Helper accounts with names such as `hermes@example.com` can download files found by search.
- When the upload folder was deleted on the server, it is recreated and the upload retried once.
- Reaction answers: at most 32 are processed at a time, a person who may not answer a card is told so
  once, and display names are cleaned before they are quoted in a reply. A failing allowlist check is
  logged without the user id.
- A message delivered twice while it waits for an attachment is added only once. A held attachment the
  gateway refuses is logged.
- Tests: shared harness, 145 offline tests, a log-leak test and a fix for the flaky sandbox cleanup.
  `bench/e2e_live.py` runs a live end-to-end suite against a real server.

## 0.2.1

- Accept the Hermes keyword-only `connect(*, is_reconnect=False)` lifecycle argument; retain idempotent connection behavior and clean reconnection after shutdown.
- Support Nextcloud 32 XML OCS responses alongside JSON, including successful empty acknowledgements without a returned message ID.
- Report empty acknowledgement IDs as `None`, not a synthetic `"0"`. Continue rejecting missing data fields, invalid IDs and malformed nonempty acknowledgements.
- Bound XML responses, reject DTDs/entities and ambiguous envelopes, and turn XML parse errors into controlled unconfirmed-send results without retrying the POST.
- Normalize XML room-type metadata and preserve lookup failure backoff.
- Add offline reconnect, XML success/error, empty acknowledgement, entity rejection and metadata regression coverage.
- Generalize public documentation, make the test SDK path configurable and add a catalog submission manifest.

## 0.2.0

- Authenticate before bounded nonce/event dedupe; release reservations after failed gateway admission.
- Validate headers and message shapes; filter bot actors by default with configurable opt-in and explicit metadata.
- Preserve standard Hermes authorization and command dispatch, including inline command admission receipts.
- Use profile-scoped configuration and secrets, lifecycle-owned HTTP sessions, explicit deadlines, exclusive listeners and partial-start cleanup.
- Validate OCS acknowledgements without blind uncertain-send retries or plain-text fallback.
- Cache room metadata with bounded storage and failure backoff; allow operation without metadata credentials.
- Add standalone, isolated tests against the real Hermes SDK and loopback HTTP servers.

Compatibility notes: bot messages are ignored by default; malformed/plain-text nested content is rejected; disconnected sends fail; each adapter uses a single bot secret. Dedupe remains bounded, in-memory and non-durable.
