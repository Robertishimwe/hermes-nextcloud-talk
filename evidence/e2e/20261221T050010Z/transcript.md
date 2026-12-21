# Live end-to-end run 20261221T050010Z

2/2 passed. Room `xkq5uqdp`. See bench/e2e_live.py for what is real and what is simulated.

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
   "id": 350,
   "message": "E2E A1: reply with exactly the word PONG-7731 and nothing else."
  }
 ],
 "webhook_acks": [
  [
   200,
   109.7
  ]
 ],
 "eyes_s": 0.46,
 "outcome": "✅",
 "replies": [
  {
   "id": 352,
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
