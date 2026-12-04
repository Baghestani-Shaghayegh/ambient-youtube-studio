# Directive — Instagram Reels

Optional extra. Publish yyour Shorts to Instagram as Reels, from the same pipeline that
puts them on YouTube. Everything here is skipped while `IG_USER_ID` is empty.

**Tools:** `execution/post_to_instagram.py`, `execution/queue_reel.py`,
`execution/post_due_reels.py`, `execution/refresh_ig_token.py`
**Queue:** `memory/reel_queue.json` · **Log:** `memory/instagram_history.md`

## The automatic flow

1. `upload_to_youtube.py` makes companion Shorts; for each one `companion_short.py` calls
   `queue_reel.py`, which writes an Instagram version (caption from `instagram.caption` in
   `channel/channel.yaml`, a "share line" burned in for the last seconds) and adds it to the
   queue with a post time (`instagram.post_hour_utc`, a day after the Short goes live).
2. `post_due_reels.py` posts everything that is due. Run it from cron every hour:
   ```
   0 * * * * cd /path/to/ambient-youtube-studio && .venv/bin/python execution/post_due_reels.py
   ```
   `--list` shows the queue. A failure sends an alert and leaves the entry for the next run.
3. `--trial` on `post_to_instagram.py` posts a **Trial Reel** (shown to non-followers first;
   Instagram shares it to followers only if it does well). Useful for testing a hook.

---

## Why it is not as simple as YouTube

Instagram will not accept a file upload. You hand Meta a **public HTTPS URL** and their
servers fetch the video. So every Reel is: upload to public storage → create a container →
wait for Meta to transcode → publish → delete the temporary file.

Tokens also expire. There is no permanent refresh token: a long-lived token lasts **60 days**
and must be extended before it dies. An expired one cannot be extended — that means signing
in by hand again.

---

## One-time setup (the user does these; Claude cannot)

**1. Instagram account**
- Settings → Account type → switch to **Business** (not Creator — Creator accounts cannot
  publish via the API).
- Link it to a Facebook Page (create an empty Page if there is none).

**2. Meta app** at [developers.facebook.com](https://developers.facebook.com/apps)
- Create app → type **Business** → add the **Instagram** product.
- Under App settings → Basic, copy the **App ID** and **App Secret**.
- In Graph API Explorer: pick the app, add permissions `instagram_basic`,
  `instagram_content_publish`, `pages_read_engagement`, then **Generate Access Token** and
  approve with the Facebook account that owns the Page.
- Development mode is enough while you post only to your own account. App Review is needed
  only to publish on behalf of other people's accounts.

**3. Find the Instagram user id**
In Graph API Explorer: `GET /me/accounts` → take the Page id → then
`GET /{page-id}?fields=instagram_business_account`. The number it returns is `IG_USER_ID`.

**4. Storage bucket** (Supabase — free)
- Storage → New bucket → name `reels` → **make it public**.
- Project settings → API → copy the URL and the `service_role` key.

**5. Put it all in `.env`**
```
IG_USER_ID=17841...
IG_ACCESS_TOKEN=<short-lived token from the explorer>
IG_APP_ID=...
IG_APP_SECRET=...
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_SERVICE_KEY=eyJ...
SUPABASE_BUCKET=reels
```
Then turn the 1-hour token into a 60-day one and confirm it worked:
```
python execution/refresh_ig_token.py --exchange <the token>
python execution/post_to_instagram.py --check
```

---

## Posting

```
python execution/post_to_instagram.py --video .tmp/final/shorts/short_01.mp4 \
    --caption "one enormous spiral turning slowly in the dark" --dry-run
python execution/post_to_instagram.py --video .tmp/final/shorts/short_01.mp4 --caption "..."
```

Always dry-run first: it checks the file, the token and the caption without posting.

- The Shorts are already 1080×1920 H.264 + AAC, which is exactly what Reels want.
- Reels must be 3 s – 15 min. Meta's transcode takes 30–90 s; the script waits.
- Limit is 100 published posts per 24 h. Daily is fine.
- Caption limit 2200 characters. Hashtags go in the caption; 3–5 is plenty.
- **Never mention rewards for following or subscribing** — incentivised engagement breaks
  YouTube's policy wherever the offer is made, including on Instagram.

## Keeping the token alive

```
python execution/refresh_ig_token.py --status     # days left
python execution/refresh_ig_token.py --refresh    # extend another 60 days
```
Check it monthly. Under 14 days left, refresh immediately. If it has already expired, the
user must generate a fresh token in the Graph API Explorer (step 2) and run `--exchange`.

## When it breaks

- **"The video file could not be downloaded"** — the bucket is not public, or the file was
  deleted too early. Check `HEAD <public url>` returns 200.
- **status_code=ERROR** — Meta could not transcode it. Almost always the codec: re-export
  H.264 + AAC in an .mp4.
- **Code 190** — token expired or the password changed; sign in again.
- **Code 9007 / limit reached** — the 24 h publishing quota; the script prints usage on
  every run.
