# hermes-nextcloud-talk

A Nextcloud Talk plugin for [Hermes Agent](https://hermes-agent.nousresearch.com/). Talk to your agent
from any Talk conversation, send it photos, files and voice messages, and approve the commands it wants
to run by tapping a reaction.

Status: 0.3.0, not released yet. It runs daily on one server and passes a live end-to-end suite
(results in [`evidence/e2e/`](evidence/e2e)). [PLAN.md](PLAN.md) lists what is still open.

## What it does

- Text in both directions through a signed Talk bot webhook.
- Photos, documents, videos and voice messages in both directions. Images go to the model's vision,
  voice messages to transcription, and small text files are read inline, the same way the Telegram
  adapter handles them.
- A file sent without a caption waits 5 seconds for your next message, so "photo, then question" reaches
  the agent as one message. With no follow-up, the agent works out from the conversation what you want
  instead of describing the file by default.
- A 👀 reaction on your message while the agent works, swapped for ✅ or ❌ when it is done.
- Command approvals, multiple-choice questions and `/reload mcp` style confirmations answered with a
  reaction. Typed `/approve` and `/deny` still work.

Talk bots can't read or post files, so a second, ordinary Nextcloud account (the helper) does the file
work. Files the agent sends therefore show up as posted by the helper, not by the bot.

## Requirements

- Nextcloud with Talk 21 or newer. Replay protection by timestamp needs Nextcloud 34. Tested on
  Nextcloud 35 with Talk 25.
- Hermes Agent 1.0.8 or newer.
- A URL where Nextcloud can reach the plugin's webhook listener, usually through your reverse proxy.
- `ffmpeg` on the Hermes host if the agent sends voice notes. Talk only shows MP3 and WAV as voice
  messages, so other formats are converted. Without ffmpeg they arrive as ordinary audio files.

## Setup

The commands below use `occ`; on Nextcloud AIO that is
`docker exec --user www-data nextcloud-aio-nextcloud php occ ...`.

1. **Install the bot.** Pick a long random secret, for example `openssl rand -hex 32`.

   ```
   occ talk:bot:install -f webhook -f response -f reaction \
       Hermes "<secret>" https://hermes.example.com/nextcloud-talk-webhook "Hermes Agent"
   occ talk:bot:list            # note the bot id
   ```

   Then add the bot to a conversation: in the conversation settings under Bots, or with
   `occ talk:bot:setup <bot-id> <conversation-token>`. The token is the last part of the
   conversation's URL.

   Already installed the bot without `reaction`? Add it with
   `occ talk:bot:state <bot-id> 1 -f webhook -f response -f reaction`.

2. **Create the helper account** (optional, but needed for files and for tappable cards), for example
   `hermes-files`. Log in as it once, create an app password under Settings > Security, and add the
   helper to every conversation the bot is in. Without the helper, text works and attachments are
   announced to the agent but not downloaded; approvals are answered by typing.

3. **Install the plugin.**

   ```
   hermes plugins install Robertishimwe/hermes-nextcloud-talk#plugin --enable
   ```

   The `#plugin` part matters: the plugin lives in the `plugin/` folder of this repository. Installing
   this way lets `hermes plugins update nextcloud-talk` keep it current.

4. **Set the environment** in `~/.hermes/.env`:

   ```
   NC_TALK_BASE_URL=https://cloud.example.com
   NC_TALK_BOT_SECRET=<secret>
   NC_TALK_API_USER=hermes-files
   NC_TALK_API_PASSWORD=<app password>
   NC_TALK_ALLOWED_USERS=<your Nextcloud user id>
   ```

   Your user id is the login name Nextcloud knows you by (`occ user:list` shows it). With accounts
   created through single sign-on it can be a long hash.

5. **Expose the listener.** The plugin listens on port 8788. Route the public URL from step 1 to it,
   for example with Caddy:

   ```
   hermes.example.com {
       reverse_proxy /nextcloud-talk-webhook 127.0.0.1:8788
   }
   ```

   Don't publish port 8788 itself to the internet.

6. **Restart the gateway** (`hermes gateway restart`, or `/restart` from a chat) and send "hello" in the
   conversation. 👀 should appear within a second or two, then the answer.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `NC_TALK_BASE_URL` | | Your Nextcloud address. Must be `https://` when a helper account is set. |
| `NC_TALK_BOT_SECRET` | | Secret given to `occ talk:bot:install`. |
| `NC_TALK_API_USER`, `NC_TALK_API_PASSWORD` | | Helper account and its app password. |
| `NC_TALK_ALLOWED_USERS` | | Comma-separated user ids allowed to use the agent. `GATEWAY_ALLOWED_USERS` also works. |
| `NC_TALK_ALLOW_ALL_USERS` | `false` | Let anyone in the bot's conversations use the agent. |
| `NC_TALK_WEBHOOK_HOST`, `_PORT`, `_PATH` | `0.0.0.0`, `8788`, `/nextcloud-talk-webhook` | Listener. |
| `NC_TALK_UPLOAD_FOLDER` | `Talk/Hermes` | Helper folder for files the agent sends. |
| `NC_TALK_MAX_ATTACHMENT_MB` | `25` | Largest file in either direction, 1 to 100. |
| `NC_TALK_REACTIONS` | `true` | Working indicator and reaction answers. |
| `NC_TALK_IGNORE_BOTS` | `true` | Ignore messages from other bots. |
| `NC_TALK_HOME_ROOM` | | Conversation token where scheduled jobs deliver by default. |

## Reactions

| Prompt | Reactions |
|---|---|
| Command approval | 👍 run once, 🔁 allow for this session, ♾️ always allow, 👎 deny |
| Multiple choice | 1️⃣ to 🔟 |
| Confirmation | 👍 once, ♾️ always, 👎 cancel |

Only people on the allowlist can answer, and Hermes' approver rules apply on top: by default only the
person who asked can approve their own command. Each card answers once. When the agent has stopped
waiting, the card says it expired. Talk returns no message id to bots, so the plugin finds each card
through the helper account; without the helper the card is still posted, but you answer by typing.

## Troubleshooting

| Symptom | Check |
|---|---|
| No reply, no 👀 | Is the bot enabled in this conversation? Does `curl -X POST https://hermes.example.com/nextcloud-talk-webhook` reach the plugin (expect 401)? Is the sender on the allowlist? |
| 👀 but no reply | Look at `~/.hermes/logs/gateway.log` and `errors.log` for the model or tool error. |
| Files are ignored | Is the helper a member of the conversation, and is its app password valid? |
| Approval card has no reactions | The bot needs the `reaction` feature (setup step 1), and the helper must be in the conversation. |
| Voice notes arrive as audio files | Install `ffmpeg` on the Hermes host. |

Ignored webhooks are logged with their type and the reason, never with message text, ids or URLs.

## Security

- Every webhook must carry a valid HMAC signature. Duplicates are dropped, and on Nextcloud 34+ so is
  anything signed more than 10 minutes ago.
- A webhook naming a different Nextcloud server in `X-Nextcloud-Talk-Backend` is rejected.
- The helper password never travels over plain HTTP, and no secret, signature or message text is logged.
- Downloads only follow paths inside the helper's own files, are size-capped while streaming, and only
  happen for files shared in the conversation the message came from.
- The helper account can read everything shared in its conversations. Give it no other access, and use
  an app password, not its login password.

## Tests and benchmarks

```
HERMES_SOURCE=/path/to/hermes python3 tests/run.py
HERMES_SOURCE=/path/to/hermes python3 bench/webhook_bench.py plugin
```

The tests run offline against a fake Nextcloud on loopback and refuse any other network access.

`bench/e2e_live.py` runs the end-to-end suite against a real server and a running gateway: the helper
posts real messages and files in a test conversation, the script delivers the matching signed
webhooks as the configured user, and it checks the replies, reactions and shared files. It needs
`E2E_ROOM`, `E2E_ACTOR_ID` and `E2E_ACTOR_NAME` besides the settings above, and writes a report to
`evidence/e2e/`.

## Credits

Started from [Cliff3c/hermes-nextcloud-talk](https://github.com/Cliff3c/hermes-nextcloud-talk) 0.2.1,
imported unchanged in the first commit. MIT licensed, see [LICENSE](LICENSE).
