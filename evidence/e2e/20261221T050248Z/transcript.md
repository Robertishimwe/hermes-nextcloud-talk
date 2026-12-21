# Live end-to-end run 20261221T050248Z

1/2 passed. Room `xkq5uqdp`. See bench/e2e_live.py for what is real and what is simulated.

## H0 captionless image paired with the next text: PASS

```json
{
 "sent": [
  {
   "id": 400,
   "message": "{file}"
  },
  {
   "id": 401,
   "message": "E2E pairing: what colour is the circle in the picture I just sent? One word."
  }
 ],
 "webhook_acks": [
  [
   200,
   4.7
  ],
  [
   200,
   2.8
  ]
 ],
 "eyes_s": 0.47,
 "outcome": "✅",
 "replies": [
  {
   "id": 403,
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

## B4 video with caption: FAIL

```json
{
 "sent": [
  {
   "id": 406,
   "message": "E2E B4: reply with the local path of the video file you received and the flower word in this caption: ORCHID."
  }
 ],
 "webhook_acks": [
  [
   200,
   2.8
  ]
 ],
 "eyes_s": 0.5,
 "outcome": "✅",
 "replies": [
  {
   "id": 408,
   "actor": "bots",
   "text": "Path: \n\nFlower word: ORCHID",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 409,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-050301-d4ff7f-video_12b7600edc3c.mp4",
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
