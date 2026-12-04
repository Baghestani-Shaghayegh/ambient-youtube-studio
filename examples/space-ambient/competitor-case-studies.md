# Worked example: competitor teardowns

How we studied competitors, and what it changed. Run your own with:

```bash
python execution/competitor_teardown.py --thumbs   # every public long video of every competitor
```

It writes `.tmp/competitors/videos.csv` (title, length, views, views/day, upload date,
thumbnail brightness) for the channels in `research.competitors`, plus your own, so a
claim like "dark thumbnails do better" can be checked against real numbers instead of
guessed.

**Rule we learned the hard way: competitors' CTR and impressions are not public.**
Only views, likes, length, dates and thumbnails are. Never build a decision on a number
you cannot actually see.

---

## Teardown 1: why their video looked sharper than ours

A competitor's 3-hour video looked crisp; ours looked soft. Two causes, both fixable:

1. **Resolution tier.** `yt-dlp -F <url>` showed their video served up to 2160p, ours
   stopped at 1080p. YouTube picks the encoder *from the uploaded resolution*: 2160p
   uploads get VP9/AV1 at a high bitrate, 1080p uploads get cheaper H.264. Even a viewer
   watching at 1080p sees a cleaner picture from a 4K upload.
   → **Upload in 4K, always** (the studio enforces it: `upload.min_height`).
2. **Subject.** Thousands of tiny sharp stars on black is the worst case for compression
   (pure high-frequency detail). Large, smooth nebula gradients compress beautifully.

What their video actually was: **~18 distinct AI stills with slow drift**, each on screen
~3 minutes, cycling 3 times over 3 hours. Ours was one 8-second clip looped 1,800 times.
→ This is why `assemble_slideshow.py` exists: many scenes, slow zoom/pan, seamless cycle.
It also ends the loop-seam problem outright and gives 15-20 thumbnail candidates per video.

## Teardown 2: why our views fell

From 411 public long videos across 7 competitors plus our own YouTube Studio data:

1. **Our drop was impressions cut after low CTR.** Weekly impressions fell ~7x as CTR
   fell from ~5% to ~3%. Not a niche-wide dip: competitors' new videos were doing *better*
   than their earlier ones.
2. **Title format did not explain views.** The same title template got 1.07M and 30K on
   one channel; a copycat using it had a median 40x lower. "sleep" and "relax" were *more*
   common in bottom-quartile titles.
3. **Each winner repeats ONE signature visual concept**: golden future cities with people;
   a dark night sky with one small lit structure; one ship over a planet; plain star fields
   for 10-hour sleep videos; no-text epic scenes. Find your one and repeat it.
4. **Scene rhythm, measured** (first 2 minutes at 360p, frame differences at 4 fps):
   the biggest hits change scene every **4-9 seconds** with moving clips; others use a few
   30-60 s shots or even one single scene. Fast moving scenes are the current winning
   pattern, but not the only one.
   Tip: download only the opening for checks like this:
   `yt-dlp -f "bv*[height<=360]" --download-sections "*00:00-02:10" <url>`
5. **Thumbnail text and badges:** one big channel added large title text and a "4K" badge
   and its later videos did worse, but that is confounded with time. Not proof either way.
   Settle thumbnail questions with YouTube Studio's **Test & compare** instead of opinions.

## What we changed because of these

- 4K uploads as a hard rule.
- Multi-scene videos instead of one looped clip; short moving scenes to match the winners.
- Slower cadence (we had drifted to 10 a month; winners post 3-5).
- Every scene gets a focal point (one strong light source, warm/cool contrast).
- Thumbnail decisions by Studio A/B test, not by rule.

## On "AI" and YouTube policy

- There is **no** rule about video durations being unique. Varied lengths are a side
  effect of assembly, not a trick. (We still add a random 0-7 minutes; it costs nothing.)
- The real risk is the **inauthentic content** policy (July 2025): mass-produced,
  templated, replicable-at-scale uploads. Ambient/sleep channels are rejected from YPP
  for this more than most. Low volume, distinct concepts and real curation are the
  protection, not labels.
- The **altered or synthetic content** disclosure is a separate thing: required when
  realistic synthetic content could be mistaken for a real place or event (a real planet
  shown as it never was). It does not affect monetization either way.
