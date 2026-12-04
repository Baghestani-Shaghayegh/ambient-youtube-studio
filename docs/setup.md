# Setup

About 30 minutes, once. You only need the steps for what you want to use:

| You want | Steps |
|---|---|
| Make videos from your scenes | 1 |
| + research your niche | 1, 2 |
| + Claude-written titles, weekly insights | 1, 2, 3 |
| + upload, playlists, Shorts, analytics | 1-5 |
| Optional extras (Instagram, alerts, AI clips, live streams) | 6 |

Or open the folder in Claude Code and type `/setup`: it checks what you have and walks you
through the rest.

## 1. Install (5 min)

You need **Python 3.10+** and **ffmpeg**.

```bash
# macOS
brew install python ffmpeg
# Ubuntu / Debian
sudo apt install python3 python3-venv ffmpeg
# Windows
winget install Python.Python.3.12 ffmpeg
```

```bash
git clone https://github.com/Baghestani-Shaghayegh/ambient-youtube-studio.git
cd ambient-youtube-studio
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Then open `channel/channel.yaml` and set at least `channel.name` and `channel.niche`.

**Check it works** (no keys needed): put 3+ images and one mp3 in `scenes/test/`, then
```bash
python execution/assemble_slideshow.py --folder scenes/test --preview 60
```

## 2. YouTube Data API key (free, 5 min) — research

1. [console.cloud.google.com](https://console.cloud.google.com) → create a project
   (e.g. "ambient-studio").
2. APIs & Services → Library → enable **YouTube Data API v3**. For your own analytics also
   enable **YouTube Analytics API**.
3. APIs & Services → Credentials → Create credentials → **API key**. Restrict it to the
   YouTube Data API.
4. In `.env`: `YOUTUBE_API_KEY=...`

Free quota: 10,000 units a day. One research run uses a few hundred.

## 3. Claude API (paid, cents per run) — titles, insights, clip analysis

Easiest: `ant auth login` (browser sign-in with a Claude Console account). Or create a key
at [console.anthropic.com](https://console.anthropic.com) and set `ANTHROPIC_API_KEY=` in
`.env`. A title costs well under a cent; a weekly report a few cents. `CLAUDE_MODEL` in
`.env` picks the model.

This is separate from Claude Code itself, which you use to *drive* the studio.

## 4. OAuth for uploads (15 min, once)

Uploading needs your permission, not just a key.

1. Same Google Cloud project → **Google Auth Platform** (OAuth consent screen) → get started.
   App name: anything ("My Ambient Studio"). Audience: **External**. Add yourself as a
   test user.
2. Clients → Create client → **Desktop app** → download the JSON → save it in the repo root
   as `credentials.json` (it is gitignored).
3. Run:
   ```bash
   python execution/authorize.py          # opens a browser; approve all permissions
   python execution/authorize.py --check  # each permission should say OK
   ```
4. **Publish the app, or it breaks every 7 days.** While the app is in *Testing*, Google
   expires the login after 7 days and every upload fails. Fix it once:
   - Host the two pages in `privacy-page/` (edit the name and email first). Free option:
     a new public GitHub repo with those two files → Settings → Pages → deploy from main.
     You get `https://<you>.github.io/<repo>/` and `.../privacy.html`.
   - Google Auth Platform → Branding: fill in the home page and privacy policy URLs.
   - Audience → **Publish app** → confirm. You'll see an "unverified app" warning when you
     sign in; that is fine for an app only you use. Click Advanced → continue.
   - Run `python execution/authorize.py` once more.
   Keep those pages online.

## 5. Your channel id and playlists

- `channel.channel_id` in `channel/channel.yaml`: YouTube Studio → Settings → Channel →
  Advanced settings (starts with `UC`). Used by analytics and the weekly report.
- In Studio, create one playlist per length you make, named starting with the length:
  "1-Hour Ambient ...", "3-Hour Ambient ...". The uploader adds each video to its match.

## 6. Optional extras

All are skipped while their keys are empty.

| Extra | What it does | Setup |
|---|---|---|
| Alerts | weekly report and failures to your phone | `NTFY_TOPIC` (easiest: install the ntfy app, pick a random topic), or Telegram, or Slack; `python execution/alert.py --test` |
| KakaoTalk alerts | same, to KakaoTalk "send to me" | `KAKAO_REST_API_KEY`, then `python execution/kakao_setup.py` |
| Instagram Reels | every Short also posted as a Reel | `directives/instagram.md` |
| AI clips | generate scenes via the Higgsfield API (paid) | `HIGGSFIELD_API_KEY_ID`/`SECRET`; `execution/generate_clips.py --help` |
| Live streams | 8-hour scheduled streams from a laptop | `directives/live_stream.md`; enable live streaming on the channel first (takes 24 h) |
| Google Sheets | push research CSVs to a sheet | enable Sheets API; `execution/export_to_sheets.py` |

## Scheduling

On a machine that stays on (a Mac mini, a small VPS):
```
# weekly report, Mondays 09:00
0 9 * * 1  cd /path/to/ambient-youtube-studio && .venv/bin/python execution/weekly_monitor.py
# Instagram queue, hourly (only if you use it)
0 * * * *  cd /path/to/ambient-youtube-studio && .venv/bin/python execution/post_due_reels.py
```
Uploads don't need scheduling: they are uploaded private with a publish time, and YouTube
publishes them.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `invalid_grant` / token expired | `python execution/authorize.py`; if weekly, do step 4 |
| `quotaExceeded` | wait until midnight Pacific time |
| `ffmpeg: command not found` | step 1 |
| "below 2160p" from the uploader | render with `--target-height 2160` (default), or `--allow-hd` once |
| No serif font for intro / text | set `fonts.serif` in `channel.yaml` to a .ttf path |
