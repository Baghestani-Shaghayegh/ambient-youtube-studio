# Lessons learned

Notes from running one space-ambient channel with this pipeline. Where we measured
something, the number is here; where it is a judgment call, it says so. The scripts
already follow these rules; this page explains why.

## Video

**Upload 4K, even from smaller sources.** YouTube picks its encoder by the resolution
of the upload, not by how much detail is in it. A 2160p upload gets VP9/AV1 at a high
bitrate; a 1080p upload starts on the cheaper H.264 tier. Viewers watching at 1080p get
a visibly cleaner stream from a 4K master. Check any video with `yt-dlp -F <url>`: our
1080p uploads topped out at 1080p and looked soft next to a competitor's 4K. Our first
28 videos went out at 1080p and can't be fixed without re-uploading. Fine detail
(stars, rain, snow) is what a codec throws away first, so it suffers most. That is why
`upload.min_height` defaults to 2160 and the uploader refuses anything smaller.

| 3-hour render | 1080p CRF 18 | 4K CRF 18 | 4K CRF 20 | 4K CRF 22 |
|---|---|---|---|---|
| file size | 18.6 GB | 50 GB | 40 GB | 31 GB |

CRF 18 (~40 Mbps) is in YouTube's recommended 35-45 Mbps for 2160p. The 18.6 GB
file took ~20 minutes to upload, so budget about 2.7x that for 4K. Upscale in the same
pass as everything else: every extra encode loses detail.

**Short moving scenes.** The most-viewed video in our niche (1.43M views) changes
scene every 4-9 s (median 7 s), and every clip moves. That is a single video,
but one scene looped for an hour is also the risky end of YouTube's inauthentic-content
policy (see Policy).

**The footage decides the loop, not the fade.** In order:
1. *Look* for one-way movers: a shooting star, a bird, a car, a drop running down
   glass. One object crossing the frame makes a clip unloopable however calm the rest
   is, and no metric catches it. Regenerate the clip.
2. Trim rough sections. Lurches at the end of a clip ruin every fade.
3. If some start/end frame pair is nearly identical, trim to it and hard-cut. Best seam.
4. Otherwise crossfade ~1 s. A longer fade is *not* smoother: it blends frames that are
   further apart in the motion (measured: a 1.5 s fade peaked at 18.6, a 2.5 s fade at
   22.4). Fine moving detail (stars, rain, snow) doubles into streaks; hard geometry
   like window frames ghosts at any fade length.
5. If the start and end frames show a different composition (a slow zoom), stop tuning:
   the clip will "breathe" at every loop. Replace it.

Boomerang loops (forward, then backward) looked wrong on our slow footage, and we
dropped them. A frame-interpolation "morph" bridge tested worse than a crossfade.
`score_loop_seam.py` automates steps 2-4 and tells you when to give up.

**Random length.** `--random-length` adds 0-7 minutes so uploads aren't all exactly
1:00:00. There is no YouTube rule about this; it just makes a catalogue look less
templated. It only adds time, so "1 Hour" in a title is always true.

**Intro.** If you fade your channel name in over the opening, watch the cut. A cut
without re-encoding snaps back to the previous keyframe: one of our videos
shipped with 10.6 s of repeated footage and had to be re-rendered and re-uploaded twice.
`add_intro.py` now re-encodes only the first minute and fails if the output length is
more than 1.5 s off.

## Scene prompts

- A **place**, not a texture. "A nebula" or "rain" gives a flat, forgettable frame;
  "an observatory on a frozen ridge under a violet nebula, one warm window lit" or "a
  lit café window on a rainy night street" gives a thumbnail.
- Give it one clear light source. It is what keeps a frame bright enough for a
  thumbnail (see the numbers below).
- Motion: **one slow camera move + one gentle natural motion**. Small motion loops; big
  motion never does.
- Phrase motion **positively**: "stars stay as fixed tiny points", not "no moving stars,
  no streaks, no zoom". Kling's filter rejected our negative-heavy prompts with
  "content you uploaded violates community guidelines".
- Expect about half of all generations to be unusable. Generate 2-3 per scene.
- Cheapest moving scenes we found: 5-second clips slowed to 10 s with frame
  interpolation, about $1.50 per video for 8 scenes (Kling 2.5 via Higgsfield, October
  2026 prices). Stills with a slow zoom cost nothing and render far smaller: 9.3 GB vs
  ~50 GB for 3 hours at CRF 18.

## Titles, thumbnails, descriptions

- **Name the place**: "Frozen Observatory", "Rainy Kyoto Backstreet". The fast-growing
  channels we measured use titles of 79-82 characters (median; range 53-99): a place,
  a mood, what is on screen.
- Thumbnail = the best frame of the video, grabbed from the source file.
  Mean brightness 0.25-0.35 and under ~15% near-black pixels: ours were 0.13 with 56%
  near-black; two fast-growing competitors were 0.27-0.36 with 7-10%.
  This studio makes 1280x720 JPEGs of 60 KB-2 MB, which works everywhere.
- Same description template on every video; only the first line (the hook) changes.
  The first line or two is what shows in search.
- Text and badges on thumbnails: our only badge thumbnail had our lowest CTR (1.4%).
  One video proves nothing; test it on yours.

## Shorts

- On our channel 3,000 Short views brought 1 subscriber (0.03%, vs 0.26% for long
  videos), but Shorts were the biggest source of new viewers and cost nothing extra.
  Judge them on reach.
- A Short title is a **feeling**, lowercase, never the place ("when the world finally
  goes quiet"). Shorts are mostly found by swiping, so the place name does little there.
- A Short whose first and last frames match loops without a visible jump.
- Link each Short to its long video with **Related video** in Studio (no API for it).

## Publishing

- **Two long videos a week at most.** The channels we tracked that stalled posted
  14-40 videos a month.
- Schedule uploads (private + publish time) instead of publishing at once, so YouTube
  has time to finish the 4K version before anyone watches. End-screen elements don't
  show while a video is private or scheduled, so check them after it goes live.
- End screen: a **playlist** element. A playlist keeps playing hands-free, which is how
  sleep and study viewers watch. One playlist per length (1-Hour, 3-Hour...) so the next
  video matches what they chose.
- Don't automate YouTube Studio with a browser. In the editor the *Trim & cut* "+" sits
  directly above the *End screen* "+": one mistimed click created an 18-minute cut on a
  published video. We caught it before saving.
- Google OAuth apps in *Testing* mode expire logins every **7 days**, which breaks a
  scheduled pipeline without warning. Publish the app (`docs/setup.md`, step 4); it needs a
  home page and a privacy page, templates in `privacy-page/`.

## Policy

- **Inauthentic content** (formerly "repetitious content", renamed July 2025) is the
  monetization rule that matters for this genre: mass-produced, near-identical videos.
  Vary what you make, and put real choices into each video.
- **Altered or synthetic** disclosure in Studio is required when realistic-looking
  scenes show things that didn't happen. `execution/set_ai_disclosure.py` explains the
  rule; the call on each video is yours.
- Content ID claims send the revenue to whoever owns the music. Use your own music, or
  music whose license explicitly allows monetized YouTube use.

## Research

- Competitors' CTR, impressions and watch time are **not public**. Anyone quoting them
  is guessing. What is public: views, likes, length, dates, titles, thumbnails.
- To study a competitor's scene rhythm without downloading hours of video:
  `yt-dlp -f "bv*[height<=360]" --download-sections "*00:00-02:10" <url>` (~3-7 MB).
- A pattern in 3 videos is an anecdote. Count before you copy.
