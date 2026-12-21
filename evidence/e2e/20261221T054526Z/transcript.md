# Live end-to-end run 20261221T054526Z

1/1 passed. Room `xkq5uqdp`. See bench/e2e_live.py for what is real and what is simulated.

## B6 agent sends image, document, voice and video natively: PASS

```json
{
 "sent": [
  {
   "id": 575,
   "message": "E2E B6: send me these four files as attachments, each with a one-word caption naming its type. Image: /opt/data/cache/scratch/e2e-fixtures/e2e-image.png ; document: /opt/data/cache/scratch/e2e-fixtures/e2e-vault.pdf ; voice note: /opt/data/cache/scratch/e2e-fixtures/e2e-voice.ogg (as a voice message) ; video: /opt/data/cache/scratch/e2e-fixtures/e2e-clip.mp4 . Use MEDIA: lines for the files."
  }
 ],
 "webhook_acks": [
  [
   200,
   123.0
  ]
 ],
 "eyes_s": 0.17,
 "outcome": "✅",
 "replies": [
  {
   "id": 577,
   "actor": "bots",
   "text": "Image\n\nDocument\n\nVoice\n\nVideo",
   "file": null,
   "messageType": "comment"
  },
  {
   "id": 578,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-054530-1bc2f0-e2e-image.png",
    "mimetype": "image/png",
    "size": "12100"
   },
   "messageType": "comment"
  },
  {
   "id": 579,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-054531-58ac97-e2e-vault.pdf",
    "mimetype": "application/pdf",
    "size": "1413"
   },
   "messageType": "comment"
  },
  {
   "id": 580,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-054532-03de4e-e2e-voice.mp3",
    "mimetype": "audio/mpeg",
    "size": "83756"
   },
   "messageType": "voice-message"
  },
  {
   "id": 581,
   "actor": "users",
   "text": "{file}",
   "file": {
    "name": "20261221-054532-f33e0d-e2e-clip.mp4",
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
