# Agent Instructions

> Mirrored in CLAUDE.md, AGENTS.md and GEMINI.md so the same instructions load in any AI
> coding assistant.

This repo is **Ambient YouTube Studio**: a pipeline that turns scenes + music into
long ambient YouTube videos, Shorts and research, with you (the AI) as the producer.

## How it is organised

**Directives (what to do)**: SOPs in `directives/`. Read the matching one before acting.
**You (deciding)**: pick the steps, run the scripts, check results, ask when a choice is
the user's (titles, thumbnails, anything paid or public).
**Execution (doing)**: deterministic Python in `execution/`. Prefer a script over doing
the work by hand; fix a script rather than working around it.

Why: if each step is 90% reliable, five steps by hand are 59% reliable. Code is ~100%.

| The user wants | Skill | Directive |
|---|---|---|
| set up, first run, a missing key | `/setup` | `docs/setup.md` |
| what works in my niche, competitors | `/research-niche` | `research_niche.md` |
| a video from a scenes folder | `/make-video` | `make_video.md` |
| upload / schedule | `/publish` | `publish.md` |
| Shorts for older videos | `/make-short` | `publish.md` |
| how are we doing | `/weekly-report` | `research_niche.md` |
| a long live stream | `/go-live` | `live_stream.md` |
| Instagram Reels | | `instagram.md` |
| what is in this clip | | `watch_video.md` |

## Where things live

- `channel/channel.yaml`: everything about THIS channel (name, schedule, competitors,
  hashtags, fonts). Scripts read it; never hard-code channel details in a script.
- `channel/metadata_style.md`, `description_template.txt`, `short_titles.txt`: the voice.
- `memory/`: notes about this channel: strategy, upload history, weekly reports. Read
  `memory/channel_strategy.md` before creative decisions. Kept out of git except templates.
- `scenes/<video>/`: the user's scenes and music. **Never delete or overwrite them** (a hook
  blocks it).
- `.tmp/`: renders and intermediates. Regenerable; safe to clean when disk is low.
- `.env`, `credentials.json`, `token_*.json`: secrets. Never print, commit or ask the user
  to paste them in chat.
- `docs/lessons-learned.md`: why the rules are what they are.

## Rules

1. **Check `execution/` before writing a new script.** Extend what exists.
2. **Ask before anything paid** (generated clips, many Claude calls) **or public**
   (publishing, posting). Uploads are always private + scheduled; titles need a yes.
3. **Look before you claim.** Read thumbnails and frames as images; ffprobe renders. Never
   say "done" on a video you have not checked.
4. **Self-anneal.** When something breaks: read the error, fix the script, test it, then
   add what you learned to the directive (limits, timings, edge cases).
5. **Improve directives, don't replace them.** Ask before rewriting or deleting one.
6. **Be honest with numbers.** Competitor CTR and watch time aren't public; say how many
   videos a pattern rests on.
