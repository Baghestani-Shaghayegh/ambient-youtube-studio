# Metadata style guide

`execution/generate_metadata.py` gives this whole file to Claude as instructions
for writing each video's title, description hook and tags. Make it yours: run
`/research-niche`, then replace the examples below with patterns measured from the
growing channels in YOUR niche. A full example built that way, for a space-ambient
channel: `examples/space-ambient/channel/metadata_style.md`.

## Title format

`[Place] — [Mood] Ambient Music & [what's on screen] — 4K`

- **Part 1, the place:** 2-5 words naming somewhere ("Rainy Kyoto Backstreet",
  "Cabin Above the Fjord", "Lighthouse at Dusk"). Different every video. People
  search for places and feelings, not for your channel name.
- **Part 2:** a mood word + "Ambient Music", then "&", then what the viewer sees in
  2-5 words ("Soft Rain on Old Rooftops", "Snow Falling Over Pines").
- **Part 3:** "4K", only if the video really is 2160p.
- Around 80 characters; max 100.
- No keyword stuffing ("for Sleep, Study & Relaxation"): those words belong in the
  tags and description.
- No emoji, no hashtags, no other channels' or brands' names.

## Hook

The hook is the only part of the description that changes per video; the rest is
`channel/description_template.txt`. ONE concrete sentence about what is literally
in the video, in plain words, like:

> Rain on a quiet street of old wooden houses, lanterns glowing as the evening
> turns to night.

Max ~160 characters (it shows in search results).

## Tags

20 tags: a mix of broad (ambient music, sleep music) and specific to the niche and
this video.

## Banned words (they read as AI-written)

Em dashes in the hook, "journey", "immersive", "serene", "tranquility", "soundscape",
"Let the...", "guide you", "drift into", "whether you're", "perfect for", "dose of",
exclamation marks, and four-paragraph parallel structure.
