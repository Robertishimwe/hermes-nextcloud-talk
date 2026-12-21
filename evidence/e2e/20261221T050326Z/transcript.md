# Live end-to-end run 20261221T050326Z

1/2 passed. Room `xkq5uqdp`. See bench/e2e_live.py for what is real and what is simulated.

## B4 video with caption: PASS

```json
{
 "sent": [
  {
   "id": 412,
   "message": "E2E B4: reply with the local path of the video file you received and the flower word in this caption: ORCHID."
  }
 ],
 "webhook_acks": [
  [
   200,
   4.7
  ]
 ],
 "eyes_s": 0.59,
 "outcome": "✅",
 "replies": [
  {
   "id": 414,
   "actor": "bots",
   "text": "Path: \n\nFlower word: ORCHID",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 415,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-050331-98e280-video_94b55c6b47a0.mp4",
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

## B6 agent sends image, document, voice and video natively: FAIL

```json
{
 "sent": [
  {
   "id": 418,
   "message": "E2E B6: send me these four files as attachments, each with a one-word caption naming its type. Image: /opt/data/cache/scratch/e2e-fixtures/e2e-image.png ; document: /opt/data/cache/scratch/e2e-fixtures/e2e-vault.pdf ; voice note: /opt/data/cache/scratch/e2e-fixtures/e2e-voice.ogg (as a voice message) ; video: /opt/data/cache/scratch/e2e-fixtures/e2e-clip.mp4 . Use MEDIA: lines for the files."
  }
 ],
 "webhook_acks": [
  [
   200,
   2.8
  ]
 ],
 "eyes_s": 0.46,
 "outcome": "✅",
 "replies": [
  {
   "id": 421,
   "actor": "bots",
   "text": "Image\n\nDocument\n\nVoice\n\nVideo",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 422,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-050342-43dc08-e2e-image.png",
    "mimetype": "image/png",
    "size": "12100"
   },
   "messageType": "comment"
  },
  {
   "id": 423,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-050342-0cb5e0-e2e-vault.pdf",
    "mimetype": "application/pdf",
    "size": "1413"
   },
   "messageType": "comment"
  },
  {
   "id": 424,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-050343-84f67c-e2e-voice.ogg",
    "mimetype": "audio/ogg",
    "size": "34725"
   },
   "messageType": "comment"
  },
  {
   "id": 425,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-050344-1db61c-e2e-clip.mp4",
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
