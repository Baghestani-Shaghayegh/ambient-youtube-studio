# Metadata style guide

`execution/generate_metadata.py` gives this whole file to Claude as instructions
for writing each video's title, description hook and tags. This is the space-ambient example. Its rules
came from measuring the titles of fast-growing channels in that niche (about 100
titles from two channels), not from guessing.

## Title format

`[Place] — [Mood] Ambient Music & [what's on screen] — 4K`

- **Part 1, the place:** 2-5 words naming somewhere ("Citadel Beyond Earth",
  "Where the Aurora Flows", "Interstellar Shores"). Different every video.
  Never a count ("Nine Distant Worlds" becomes "Distant Worlds") and never a category.
- **Part 2:** a mood word + "Ambient Music" (Space / Deep Space / Dark / Cinematic /
  Sci-Fi / Celestial / Atmospheric / Dream), then "&", then what the viewer sees in
  2-5 words ("Frozen Temple Atmospheres", "Ringed Planets Above the Clouds").
- **Part 3:** "4K", only if the video really is 2160p.
- Separator: em dash, exactly three segments. Around 80 characters; max 100.
- **Never the duration.** None of the measured winner titles mention hours.
- No "for Sleep, Study & Relaxation". That is keyword stuffing; sleep and study
  keywords belong in the tags and description.
- No emoji, no hashtags, no other channels' or brands' names.

## Hook

The hook is the only part of the description that changes per video; the rest is
`channel/description_template.txt`. ONE concrete sentence about what is literally
in the video, in plain words, like:

> A spiral galaxy, a ringed giant, a blue star cluster and four more quiet corners
> of space, each one slowly drawing you in.

Max ~160 characters (it shows in search results).

## Tags

20 tags: a mix of broad (ambient music, sleep music) and specific (space ambient,
ambient drone, deep space music).

## Banned words (they read as AI-written)

Em dashes in the hook, "journey", "immersive", "serene", "tranquility", "soundscape",
"Let the...", "guide you", "drift into", "whether you're", "perfect for", "dose of",
"explore the cosmos", exclamation marks, and four-paragraph parallel structure.
