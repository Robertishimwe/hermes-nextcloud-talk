# hermes-nextcloud-talk

A Nextcloud Talk platform plugin for [Hermes Agent](https://hermes-agent.nousresearch.com/).

Status: under active development. Not ready for production until every item in the
definition of done in [PLAN.md](PLAN.md) is checked with evidence.

## What it adds over the original

This started as a fork of [Cliff3c/hermes-nextcloud-talk](https://github.com/Cliff3c/hermes-nextcloud-talk)
0.2.1, imported unchanged in the first commit. That version is text-only, and on current Hermes every
inbound message is refused (its issue #1). Planned for 0.3.0:

- The metadata refusal fixed, plus tighter replay and origin checks.
- Images, files, videos and voice messages in both directions, through a helper Nextcloud account.
  Talk bots can't read or post files on their own.
- A 👀 reaction while Hermes works, swapped for ✅ or ❌ when it finishes.
  Talk has no typing indicator for bots.
- Command approvals and multiple-choice questions answered by tapping a reaction.

## License

MIT. See [LICENSE](LICENSE).
