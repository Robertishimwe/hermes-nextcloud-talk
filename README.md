# hermes-nextcloud-talk

A Nextcloud Talk plugin for [Hermes Agent](https://hermes-agent.nousresearch.com/). Talk to your agent
from any Talk conversation, send it photos, files and voice messages, and approve the commands it wants
to run by tapping a reaction.

Status: under active development. Version 0.3.0 is not released yet. [PLAN.md](PLAN.md) lists what has to
pass on a real server before it is.

## What it does

- Text in both directions through a signed Talk bot webhook.
- Photos, documents, videos and voice messages in both directions. Images go to the model's vision,
  voice messages to transcription, and small text files are read inline, the same way the Telegram
  adapter handles them.
- A 👀 reaction on your message while the agent works, swapped for ✅ or ❌ when it is done.
- Command approvals, multiple-choice questions and `/reload mcp` style confirmations answered with a
  reaction. Typed `/approve` and `/deny` still work.

Talk bots can't read or post files, so a second, ordinary Nextcloud account (the helper) does the file
work. Files the agent sends therefore show up as posted by the helper, not by the bot. Talk gives bots
no other way to post a file.

## Requirements

- Nextcloud with Talk 21 or newer. The signed timestamp used for replay protection needs Nextcloud 34.
- Hermes Agent with the plugin system (tested on 1.0.8).
- A URL where Nextcloud can reach the plugin's webhook listener, usually through your reverse proxy.

## Setup

1. Install the bot in Nextcloud. Pick a long random secret.

   ```
   occ talk:bot:install -f webhook -f response -f reaction \
       Hermes "<secret>" https://hermes.example.com/nextcloud-talk-webhook "Hermes Agent"
   ```

   Then add it to a conversation, either in the conversation settings under Bots or with
   `occ talk:bot:setup <bot-id> <conversation-token>`.

2. Create the helper account, for example `hermes-files`, and an app password for it. Add the helper to
   every conversation where you want attachments.

3. Install the plugin and set the environment:

   ```
   hermes plugins install Robertishimwe/hermes-nextcloud-talk#plugin --enable
   ```

   The `#plugin` part matters: the plugin lives in the `plugin/` folder of this repository. Copying that
   folder to `~/.hermes/plugins/nextcloud-talk/` by hand also works, but then `hermes plugins update`
   can't track it.

   ```
   NC_TALK_BASE_URL=https://cloud.example.com
   NC_TALK_BOT_SECRET=<secret>
   NC_TALK_API_USER=hermes-files
   NC_TALK_API_PASSWORD=<app password>
   ```

4. Restart the Hermes gateway and point your reverse proxy at port 8788. Send "hello" in the
   conversation.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `NC_TALK_BASE_URL` | | Your Nextcloud address. Must be `https://` when a helper account is set. |
| `NC_TALK_BOT_SECRET` | | Secret given to `occ talk:bot:install`. |
| `NC_TALK_API_USER`, `NC_TALK_API_PASSWORD` | | Helper account. Without it, attachments are announced to the agent but not downloaded. |
| `NC_TALK_WEBHOOK_HOST`, `_PORT`, `_PATH` | `0.0.0.0`, `8788`, `/nextcloud-talk-webhook` | Listener. Don't publish the port to the internet; let the proxy reach it. |
| `NC_TALK_UPLOAD_FOLDER` | `Talk/Hermes` | Helper folder for files the agent sends. |
| `NC_TALK_MAX_ATTACHMENT_MB` | `25` | Largest file in either direction. |
| `NC_TALK_REACTIONS` | `true` | Working indicator and reaction answers. |
| `NC_TALK_IGNORE_BOTS` | `true` | Ignore messages from other bots. |
| `NC_TALK_HOME_ROOM` | | Conversation token for scheduled-job delivery. |

## Reactions

| Prompt | Reactions |
|---|---|
| Command approval | 👍 run once, 🔁 allow for this session, ♾️ always allow, 👎 deny |
| Multiple choice | 1️⃣ to 🔟 |
| Confirmation | 👍 once, ♾️ always, 👎 cancel |

Only people Hermes already lets talk to the agent can answer, and Hermes' approver rules apply on top.
Each card answers its own request once. When the agent has stopped waiting, the card says it expired.
Seeing your reactions needs the bot's `reaction` feature; the 👀 indicator works without it.

## Security

- Every webhook must carry a valid HMAC signature. Duplicates are dropped, and on Nextcloud 34+ so is
  anything signed more than 10 minutes ago.
- A webhook naming a different Nextcloud server in `X-Nextcloud-Talk-Backend` is rejected.
- The helper password never travels over plain HTTP, and no secret, signature or message text is logged.
- Downloads only follow paths inside the helper's own files, are size-capped while streaming, and only
  happen for files shared in the conversation the message came from.

## Tests and benchmarks

```
HERMES_SOURCE=/path/to/hermes /path/to/hermes/.venv/bin/python tests/run.py
HERMES_SOURCE=/path/to/hermes /path/to/hermes/.venv/bin/python bench/webhook_bench.py plugin
```

The tests run offline against a fake Nextcloud on loopback and refuse any other network access.
`bench/live_files_check.py` exercises the helper file path against a real server, in the helper's own
note-to-self conversation.

## Credits

Started from [Cliff3c/hermes-nextcloud-talk](https://github.com/Cliff3c/hermes-nextcloud-talk) 0.2.1,
imported unchanged in the first commit. MIT licensed, see [LICENSE](LICENSE).
