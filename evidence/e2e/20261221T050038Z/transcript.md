# Live end-to-end run 20261221T050038Z

7/9 passed. Room `xkq5uqdp`. See bench/e2e_live.py for what is real and what is simulated.

## B1 captioned image described: PASS

```json
{
 "sent": [
  {
   "id": 356,
   "message": "E2E B1: what animal word and number are written in this image? One line."
  }
 ],
 "webhook_acks": [
  [
   200,
   9.3
  ]
 ],
 "eyes_s": 0.57,
 "outcome": "✅",
 "replies": [
  {
   "id": 358,
   "actor": "bots",
   "text": "Giraffe, 4817. The 7 is clipped at the right edge, so there may be more digits after it.",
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

## H0 captionless image paired with the next text: FAIL

```json
{
 "sent": [
  {
   "id": 361,
   "message": "{file}"
  },
  {
   "id": 362,
   "message": "E2E pairing: what colour is the circle in the picture I just sent? One word."
  }
 ],
 "webhook_acks": [
  [
   200,
   2.5
  ],
  [
   200,
   6.3
  ]
 ],
 "eyes_s": 0.52,
 "outcome": "✅",
 "replies": [
  {
   "id": 364,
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
   "id": 367,
   "message": "E2E B2: what is the vault code in this PDF? One line."
  }
 ],
 "webhook_acks": [
  [
   200,
   5.8
  ]
 ],
 "eyes_s": 0.77,
 "outcome": "✅",
 "replies": [
  {
   "id": 369,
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
   "id": 372,
   "message": "E2E B2: what is the backup tape labelled? One line."
  }
 ],
 "webhook_acks": [
  [
   200,
   4.5
  ]
 ],
 "eyes_s": 0.53,
 "outcome": "✅",
 "replies": [
  {
   "id": 374,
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
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=140 reply_to_id=None",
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
   "id": 377,
   "message": "{file}"
  }
 ],
 "webhook_acks": [
  [
   200,
   4.3
  ]
 ],
 "eyes_s": 5.68,
 "outcome": "✅",
 "replies": [
  {
   "id": 379,
   "actor": "bots",
   "text": "🎙️ \"Hi Hermes. The team meeting moved to Thursday at 4. The Code Word is Lighthouse. Please confirm the day and the Code Word.\"",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 380,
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
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=186 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```

## B4 video with caption: FAIL

```json
{
 "sent": [
  {
   "id": 383,
   "message": "E2E B4: reply with this video's file name and the flower word in this caption: ORCHID."
  }
 ],
 "webhook_acks": [
  [
   200,
   3.8
  ]
 ],
 "eyes_s": 0.53,
 "outcome": "✅",
 "replies": [
  {
   "id": 385,
   "actor": "bots",
   "text": "File name: video_42690be67775.mp4. Flower word: ORCHID.",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] File share received (1 file(s) in webhook)",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=86 reply_to_id=None",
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
   "id": 388,
   "message": "E2E E4: reply with just the word RECEIVED and this file's size in MB."
  }
 ],
 "webhook_acks": [
  [
   200,
   7.5
  ]
 ],
 "eyes_s": 1.06,
 "outcome": "✅",
 "replies": [
  {
   "id": 390,
   "actor": "bots",
   "text": "RECEIVED 24 MB (25,165,824 bytes)",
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
 "webhook_to_inbound_s": 1.12
}
```

## B5 file over the limit refused with a note: PASS

```json
{
 "sent": [
  {
   "id": 393,
   "message": "E2E B5: did this file reach you? One line."
  }
 ],
 "webhook_acks": [
  [
   200,
   2.5
  ]
 ],
 "eyes_s": 0.54,
 "outcome": "✅",
 "replies": [
  {
   "id": 395,
   "actor": "bots",
   "text": "No, e2e-big-26mb.bin didn't reach me. It's over the 25 MB limit, so it wasn't downloaded.",
   "file": null,
   "messageType": "comment"
  }
 ],
 "adapter_log": [
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Leave'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Join'",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] File share received (1 file(s) in webhook)",
  "INFO gateway.run: inbound message: platform=nextcloud_talk user=h:e0cda6cf17 chat=h:8cdfda0ba8 msg_len=130 reply_to_id=None",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: system message name='reaction_revoked' files=0",
  "INFO hermes_plugins.nextcloud_talk.adapter: [nextcloud-talk] Webhook ignored: event type not handled type='Undo'"
 ]
}
```
