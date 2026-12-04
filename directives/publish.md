# Directive: Publish a video

> SOP for taking a finished video to a scheduled YouTube upload with its playlist and
> companion Shorts. Living document. Skill: `/publish`.

## Goal

The video uploaded **private + scheduled** for the next publish slot, with title,
description, tags, thumbnail, playlist membership, and up to 3 companion Shorts
scheduled. The user approved the title and thumbnail. Two manual Studio steps listed
for the user.

## Inputs

- The finished video (`.tmp/final/final_<name>_intro.mp4` or `final_<name>.mp4`)
- A chosen thumbnail (from `/make-video`, 1280x720)
- What is in the video, in a sentence (or run `execution/analyze_video.py` on it)

## Tools

| Script | Use |
|---|---|
| `execution/generate_metadata.py` | Claude writes title, hook and tags following `channel/metadata_style.md` |
| `execution/next_publish_time.py` | next slot from `schedule` in `channel/channel.yaml` |
| `execution/upload_to_youtube.py` | quality gate → upload → thumbnail → playlist → companion Shorts |
| `execution/add_to_playlist.py` | (called by the uploader) matching-length playlist |
| `execution/companion_short.py` | (called by the uploader) cut, check and schedule Shorts |
| `execution/update_video_metadata.py` | fix title/description/tags after upload |
| `execution/reschedule_video.py` | move the publish time |

## Steps

1. **Metadata.**
   ```bash
   python execution/generate_metadata.py --theme "<what is on screen>" --duration <hours> --file <video>
   ```
   Saves `.tmp/metadata_<n>.json`. Show the user the title, the hook (first line of the
   description) and the tags. **Wait for explicit approval.** This is the one step that
   always needs a yes: titles are the biggest lever the user controls.
   The rest of the description is `channel/description_template.txt`, the same on every
   video. Never write a custom description.

2. **Slot.** `python execution/next_publish_time.py` → e.g. `2026-06-05T13:00:00` (UTC).
   Don't ask the user for a time; the schedule is in `channel.yaml`.

3. **Upload.**
   ```bash
   python execution/upload_to_youtube.py --video <video> --metadata .tmp/metadata_<n>.json \
       --schedule <slot> --thumbnail <thumb.jpg>
   ```
   Before a single byte is sent it **refuses**:
   - a video below `upload.min_height` (2160 by default; see `docs/lessons-learned.md`),
   - a file with no audio,
   - a thumbnail that is not exactly 1280x720, or is under 60 KB / over 2 MB.

   `--allow-hd` overrides the 4K rule for one upload; write down why in
   `memory/upload_history.md`.

   After the upload it automatically:
   - sets the thumbnail,
   - adds the video to the playlist whose title starts with `<N>-Hour` (N = length rounded
     to the nearest hour). Create those playlists in Studio once: "1-Hour ...", "2-Hour ...",
   - makes up to `schedule.shorts_per_video` companion Shorts from the scenes that work as
     Shorts (bright centre crop, clear subject, start ≈ end frame for the autoloop),
     checks each finished Short for a scene change, and schedules one per day,
   - queues each Short as an Instagram Reel, if Instagram is set up.

   None of these after-steps can fail the upload; each prints the command to re-run it.

4. **Tell the user the two manual steps** (the YouTube API has no endpoint for either):
   - **End screen** on the long video, ~20 s: Studio → Editor → End screen → Apply
     template → Import from video → pick a published video of the same length → Save.
     Use a **Playlist element + Subscribe**: the playlist is the only element that keeps
     playing hands-free, which is the point for sleep content.
   - **Related video** on each Short: Studio → the Short → Details → Related video → pick
     the long video → Save. It is the only link to the long video that Shorts viewers see.

   Don't try to automate Studio with a browser: the *Trim & cut* "+" sits directly above
   the *End screen* "+", and one mistimed click created an 18-minute cut on a published
   video (caught before saving).

5. **Log and report.** The uploader logs to `memory/upload_history.md`. Report: title,
   URL, scheduled time, Shorts and their times, and the two manual steps with Studio links.

## Rules worth keeping

- **Long videos: 2 a week at most.** Every channel in our research that over-posted
  stalled or died. Consistency beats volume.
- **Shorts are for reach, not subscribers.** On our channel 3,000 Short views brought
  1 subscriber (0.03% vs 0.26% for long videos), but they were the biggest source of new
  viewers and cost nothing to make. Keep making them; judge them on reach.
- Shorts get a lowercase *feeling* title from `channel/short_titles.txt`, never the
  place name, and "Full N hour version on the channel" + link in the description.
- Keep the local render until its Shorts exist; `companion_short.py --audit` lists long
  videos without Shorts and `--fix` makes them.

## Edge cases

- **"Token expired / invalid_grant"**: run `python execution/authorize.py`. If this happens
  every 7 days, the OAuth app is still in Testing; publish it (`docs/setup.md`, step 4).
- **Quota**: an upload costs ~1,600 units of the 10,000/day YouTube quota; updating a
  description costs 50. Bulk edits on a big channel can hit the limit; continue tomorrow.
- **Upload time**: a 1-hour 4K file (~3.5 GB) takes a while on home upload speeds. Start
  well before the slot; the video stays private until it.
- **No playlist found**: create "<N>-Hour ..." in Studio, or pass `--playlist-id`, or
  `--no-playlist`.
