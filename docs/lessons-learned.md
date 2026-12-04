# Lessons learned

What months of running a real ambient channel with this pipeline taught us. Each lesson
comes from a mistake or a measurement, not a guess. The scripts already follow these rules;
this page explains why.

## Video

**Upload 4K, even from smaller sources.** YouTube picks its encoder by the resolution of the
upload, not by how much detail is in it. A 2160p upload gets VP9/AV1 at a high bitrate; a
1080p upload gets the cheap H.264 tier. Viewers watching at 1080p get a visibly cleaner
stream from a 4K master. You can check any video with `yt-dlp -F <url>`: our 1080p uploads
topped out at 1080p and looked soft next to a competitor's; every 4K upload since serves
up to 2160p. Dark scenes with fine detail (stars, rain, snow) suffer most, because fine
high-contrast detail is the first thing a codec throws away. That is why `upload.min_height`
defaults to 2160 and the uploader refuses anything smaller.

| 3-hour 4K render | CRF 18 | CRF 20 | CRF 22 |
|---|---|---|---|
| file size | 50 GB | 40 GB | 31 GB |

CRF 18 (~40 Mbps) is about YouTube's own 2160p target; more bits stop being visible.
Upscale in the same pass as everything else: every extra encode loses detail.

**Many short moving scenes beat one long loop.** Measured on the biggest videos in our
niche: scenes change every 4-9 s (median 7 s), and the clips move. One scene looped for an
hour is also the pattern YouTube's *inauthentic content* policy (July 2025, formerly
"repetitious content") is aimed at. One theme per video, a different viewpoint per scene.

**The footage decides the loop, not the fade.** In order:
1. *Look* for one-way movers (shooting stars, comets, light streaks, a passing ship). One
   object moving across the frame makes a clip unloopable however calm the rest is, and no
   metric catches it. Regenerate the clip.
2. Trim rough sections. Lurches at the end of a clip ruin every fade.
3. If some start/end frame pair is nearly identical, trim to it and hard-cut. Best seam.
4. Otherwise crossfade ~1 s. A longer fade is *not* smoother: it blends frames that are
   further apart in the motion. Dense star fields double into streaks; hard geometry
   (window frames) ghosts at any fade length.
5. If the start and end frames show a different composition (a slow zoom), stop tuning:
   the clip will "breathe" at every loop. Replace it.

Boomerang loops (play forward then backward) look wrong to viewers; don't. Frame
interpolation "morph" bridges tested worse than a crossfade.

`score_loop_seam.py` automates steps 2-4 and tells you when to give up.

**Random length.** `--random-length` adds 0-7 minutes so uploads aren't all exactly
1:00:00. There is no YouTube rule about this; it simply makes a catalogue look less
templated. It only adds time, so "1 Hour" in a title is always true.

**Intro.** A channel name fading in over the first seconds costs nothing and brands every
video. `add_intro.py` only re-encodes the first minute and checks its own output length:
once, a cut on the wrong keyframe repeated 10 s of video, and nobody noticed until after
publishing.

## Scene prompts

- A **place**, not a texture. "A nebula" makes a flat, forgettable frame; "an observatory
  on a frozen ridge under a violet nebula, one warm window lit" makes a thumbnail.
- One strong light source and a warm/cool contrast. Large detailed subject, no big empty
  areas. "Natural cinematic color grading" instead of "vivid".
- Motion: **one slow camera move + one gentle natural motion**. Small motion loops; big
  motion never does.
- Phrase motion **positively**: "stars stay as fixed tiny points", not "no moving stars,
  no streaks, no zoom". Some video models (Kling in our tests) get worse, or refuse, when
  a prompt is stacked with negatives.
- Expect about half of all generations to be unusable. Generate 2-3 per scene.
- Cheapest moving scenes we found: 5-second clips slowed to 10 s with frame interpolation
  (8 scenes ≈ $1.50 per video at API prices in late 2026). Stills with a slow zoom cost
  nothing and still work.

## Titles, thumbnails, descriptions

- **Name the place.** "Frozen Observatory — Calm Ambient Music & Northern Lights — 4K"
  beats an abstract mood title. People search for places and feelings, not for your brand.
- Your channel name in titles brings no search traffic until people know it.
- Thumbnail = the best frame of the video, never a screenshot (grab it from the source).
  Bright enough (mean luma 0.25-0.35), little near-black, 1280x720, 60 KB-2 MB.
  YouTube stores thumbnails at 1280x720; there is no "4K thumbnail".
- Same description template on every video, only the first line (the hook) changes.
  The first ~150 characters show in search; that is the hook's job.
- Text and badges on thumbnails: our data was mixed and confounded with time. Test it.

## Shorts

- On our channel 3,000 Short views brought 1 subscriber (0.03%, vs 0.26% for long videos),
  but Shorts were the biggest source of *new* viewers and cost nothing extra. Judge them on
  reach, not subscribers.
- A Short title is a **feeling**, lowercase, never the place ("when the world finally goes
  quiet"). The place name works for search; Shorts aren't found by search.
- A Short whose first and last frames match autoloops seamlessly; viewers rewatch without
  noticing, and that rewatch counts.
- Link each Short to its long video with **Related video** in Studio (no API for it).

## Publishing

- **Two long videos a week at most.** Every channel we tracked that over-posted stalled.
- Schedule uploads (private + publish time) instead of publishing at once: it gives the
  processing time to reach 4K before anyone watches.
- End screen: a **playlist** element, not a single video. A playlist keeps playing hands-free,
  which is exactly how sleep and study viewers watch. One playlist per length (1-Hour,
  3-Hour...) so the next video matches what they chose.
- Never automate YouTube Studio with a browser. In the editor the *Trim & cut* "+" sits
  right above the *End screen* "+"; one mistimed click cut 18 minutes out of a live video.
- Google OAuth apps in *Testing* mode expire tokens every **7 days**, which breaks a
  scheduled pipeline silently. Publish the app (`docs/setup.md`, step 4); it needs a home
  page and a privacy page, templates in `privacy-page/`.

## Policy

- Mark videos as **altered or synthetic** in Studio when realistic-looking scenes are AI
  generated (`execution/set_ai_disclosure.py` explains the rule). It does not hurt reach.
- *Inauthentic content* (formerly *repetitious content*) is the monetization rule that
  matters for this genre: mass-produced, near-identical videos. Vary themes, scenes,
  lengths and music; put real choices into each video. Automation is fine; sameness isn't.
- Never offer rewards for subscribing or following, on any platform.
- Use music you have rights to (your own, a licensed library, or a generator whose terms
  allow monetized use). Content ID claims take the revenue.

## Research

- Competitors' CTR, impressions and watch time are **not public**. Anyone quoting them is
  guessing. What is public: views, likes, length, dates, titles, thumbnails.
- To study a competitor's scene rhythm without downloading hours of video:
  `yt-dlp -f "bv*[height<=360]" --download-sections "*00:00-02:10" <url>` (~5 MB).
- A pattern in 3 videos is an anecdote. Count before you copy.
