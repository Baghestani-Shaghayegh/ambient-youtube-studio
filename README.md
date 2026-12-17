# Ambient YouTube Studio

**Turn a folder of scenes and one music track into a seamless 4K ambient video, then
schedule it on YouTube with title, thumbnail, playlist and Shorts, by talking to Claude Code.**

Built for running a real sleep / study / ambient music channel, and kept after months of
weekly uploads. Bring scenes from any tool you like (Midjourney, ChatGPT, Kling, Runway,
Sora, Veo, your own photos). The studio does the slow, error-prone part.

[![A video made with this studio: click to watch on YouTube](https://img.youtube.com/vi/erp_XcvRxEA/maxresdefault.jpg)](https://youtu.be/erp_XcvRxEA)

<sub>▶ A video made with this studio. Click to watch it on YouTube. · [View the channel](https://www.youtube.com/@veilastra?sub_confirmation=1)</sub>

```
 scenes/frozen-lake/          you: "/make-video frozen-lake"
   01.png 02.png 03.mp4  ──►  seamless 60-min 4K render + 3 thumbnail candidates
   04.png music.mp3
                              you: "/publish"
                         ──►  Claude-written title (you approve) → private upload
                              scheduled for your next slot → playlist → 3 Shorts,
                              one a day → (optional) Instagram Reels

 every Monday            ──►  "/weekly-report": your numbers, competitors' breakout
                              videos, one thing to try next week, sent to your phone
```

## What's inside

| | |
|---|---|
| 🎬 **Video assembly** | stills and clips mixed, slow zoom/pan on stills, crossfades, a loop with no visible seam, any length, 4K by default. A loop scorer tells you which clips will jump *before* you render. |
| 🖼 **Thumbnails** | picks the best frames from the source, checks brightness and size, adds a 4K badge. |
| ✍️ **Metadata** | Claude writes titles, hooks and tags in *your* channel's style (`channel/metadata_style.md`). |
| 📤 **Publishing** | quality gate (refuses non-4K, no audio, bad thumbnail) → upload → schedule → playlist → companion Shorts that autoloop. |
| 🔍 **Research** | finds the channels *rising* in your niche (not just the big ones), tears down their videos, tracks them weekly. |
| 🧠 **Memory** | Claude keeps your strategy, upload history and weekly reports in `memory/`, so it knows your channel. |
| 📡 **Extras (optional)** | 8-hour live streams from a laptop, Instagram Reels queue, AI clip generation, alerts to ntfy / Telegram / Slack / KakaoTalk. |

Claude Code skills: `/setup` · `/research-niche` · `/make-video` · `/publish` ·
`/make-short` · `/weekly-report` · `/go-live`

## Your first video (no coding needed)

You don't need to know how to code. Claude installs everything and runs the commands;
you just answer its questions. No API keys are needed for your first video.

**1. Get Claude Code.** Install the [Claude desktop app](https://claude.ai/download) and
open its **Code** tab (or use [Claude Code](https://claude.com/claude-code) in a terminal).
It needs a paid Claude plan.

**2. Download this studio.** Open the
[latest release](https://github.com/Baghestani-Shaghayegh/ambient-youtube-studio/releases/latest),
scroll to **Assets** and click **Source code (zip)**. Unzip it somewhere easy, like your
Desktop. A release is a tested version, so start there. (Want the newest, untested
changes instead? On this page, click the green **Code** button → **Download ZIP**.)

**3. Open the folder in Claude Code** (choose the unzipped folder; from a release it is
named with the version, like `ambient-youtube-studio-1.0.0`).

**4. Copy this message and send it to Claude:**

```text
Set up Ambient YouTube Studio on my computer and help me make my first video.
Run the commands for me and explain each step in plain words. Install what is
missing (Python, ffmpeg and the requirements) and ask me before installing anything.
Then create the folder scenes/my-first-video and tell me what to put in it. When I
say the files are in, make a 60-second preview and open it for me.
```

**5. Add your scenes.** When Claude asks, put **3 or more images** (or short video clips,
from any tool: Midjourney, ChatGPT, Kling, your own photos) and **one music file** (mp3)
into `scenes/my-first-video/`. Name them `01`, `02`, `03`... in the order you want them.
Then tell Claude "they're in".

**6. Watch the preview.** If you like it, say *"make the full 1-hour 4K version"*.
That takes about 20 minutes.

That's your first video. When you want research and automatic uploading, type `/setup`:
Claude walks you through the free keys, one step at a time (about 30 minutes, once).

No scenes yet? Ask Claude *"write me 8 scene prompts for a [your theme] video"* and paste
them into your image or video tool.

<details>
<summary>Prefer the terminal? The same thing by hand</summary>

You need Python 3.10+ and ffmpeg.

```bash
git clone https://github.com/Baghestani-Shaghayegh/ambient-youtube-studio.git
cd ambient-youtube-studio
git checkout "$(git describe --tags --abbrev=0)"   # optional: the latest release
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# put 3+ images/clips and one mp3 in scenes/my-first-video/, then:
python execution/assemble_slideshow.py --folder scenes/my-first-video --preview 60
```

The preview lands in `.tmp/final/`. For the full hour run it again without `--preview`
and with `--duration 3600`. Setup details: [docs/setup.md](docs/setup.md).

</details>

## Make it yours

Everything about your channel is in **`channel/`**, not in the code:

- `channel.yaml`: name, niche, upload days and hour, competitors, hashtags, font
- `metadata_style.md`: how your titles and tags should read
- `description_template.txt`: the description every video gets
- `short_titles.txt`: titles for Shorts

They start neutral: no competitors, no niche. `/research-niche` finds the channels
growing in *your* niche and fills them in with you, or ask Claude "set this up for a
rainy-café lofi channel". A complete filled-in example is in
[examples/space-ambient/channel/](examples/space-ambient/channel/).

## What it costs

| | |
|---|---|
| YouTube API | free (10,000 units/day; an upload uses ~1,600) |
| Claude API (titles, reports) | cents per video |
| Scenes | your tool of choice. Stills with slow motion: free. Generated clips: roughly $1-2 per video for 8 short clips at late-2026 API prices |
| Music | your own or licensed. Make sure you may monetize it |
| Disk | a 1-hour 4K render is ~3.5 GB |

## Honest notes

- **This won't make a channel succeed on its own.** It removes the hours of rendering and
  uploading so you can spend them on what matters: the scenes, the music, the titles.
  In our niche about 1 in 4 new channels passed 1,000 subscribers.
  [examples/space-ambient/](examples/space-ambient/) has the research behind that number.
- **YouTube's inauthentic-content policy** (July 2025) targets mass-produced, near-identical
  videos. Automate the work, not the sameness: vary themes, scenes and music, and mark
  realistic AI scenes as *altered or synthetic* in Studio. See
  [docs/lessons-learned.md](docs/lessons-learned.md#policy).
- Two things have no API and stay manual (2 minutes per video): the end screen and each
  Short's *related video*. `/publish` gives you direct links.
- Tested on macOS and Linux. Windows should work (Python + ffmpeg) but is less tested.

## Learn from our mistakes

[docs/lessons-learned.md](docs/lessons-learned.md) is the most useful page here even if
you never run the code: why 4K uploads look better even from smaller sources, why the
footage decides the loop and not the fade, why Shorts bring viewers but not subscribers,
and the one click in YouTube Studio that nearly cut 18 minutes out of a published video.

## How it works

Three layers, so an AI can run a real pipeline reliably:

```
directives/   what to do: plain-English SOPs, one per job          ← you can edit these
Claude Code   decides: reads the SOP, runs scripts, checks results, asks you
execution/    does: ~40 deterministic Python scripts (ffmpeg, YouTube API)
```

Claude improves the directives as it learns (API limits, edge cases), so the studio gets
better the more you use it. Works with other coding agents too: `AGENTS.md` and `GEMINI.md`
hold the same instructions.

```
channel/      your channel's identity and settings
scenes/       your scenes + music, one folder per video   (not in git)
memory/       your strategy, history, reports             (not in git)
.tmp/         renders and intermediates, safe to delete   (not in git)
docs/         setup, lessons learned
examples/     a full worked niche research
privacy-page/ templates for the Google OAuth app (keeps uploads working past 7 days)
```

## Updating

When a new version comes out (watch the repo → **Custom → Releases** to get an email),
download the new release and copy your own folders into it: `channel/`, `memory/`,
`scenes/` and your `.env`, `credentials.json` and `token_*.json`. Nothing else in the
folder is yours. If a release says it added settings to `channel/channel.yaml`, copy those
new lines into yours. If you used `git clone`, run `git pull` instead (if it refuses because
you edited `channel/`, run `git stash`, `git pull`, `git stash pop`). What changed in each version is on the
[releases page](https://github.com/Baghestani-Shaghayegh/ambient-youtube-studio/releases).

## Contributing

Issues and PRs welcome, especially: other niches' `channel/` setups, Windows fixes, and
new lessons with the numbers behind them. Maintainers: how to publish a version is in
[docs/releasing.md](docs/releasing.md).

## License

MIT. Your videos, scenes and music are yours.
