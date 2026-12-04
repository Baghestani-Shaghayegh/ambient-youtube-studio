"""
go_live.py

Run a scheduled live broadcast from the assets built by build_stream.py: wait for the
start time, push the stream to YouTube, reconnect on any drop, end the broadcast when
the plan runs out.

How it streams: two inputs read at real-time speed (-re) — the concat list of
pre-encoded 4K video assets and the pre-built 8 h audio track — muxed with -c copy
straight to RTMP. Nothing is re-encoded live, so a laptop can run it for hours at
almost no CPU.

Reconnects resume at the right place instead of restarting. Position is always taken
from the wall clock (now minus scheduled start), so after a drop the stream continues
from where the broadcast should be, and the finish time never slides.

The computer must stay awake. On macOS the script re-launches itself under
`caffeinate -dimsu`; on Linux/Windows, turn off sleep yourself for the stream's length.
Plug in the charger: nothing stops a laptop sleeping on a closed lid or a flat battery.

The stream key is read from the API at connect time and held only in memory.

Usage:
  python execution/go_live.py --kind test --duration 600      # private 10-min test
  python execution/go_live.py --kind main                      # the real broadcast
"""
import argparse, json, os, subprocess, sys, time, warnings
from datetime import datetime, timezone
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).parent.parent
OUT = ROOT / ".tmp" / "stream"
LOG = OUT / "golive.log"


def log(msg):
    line = f"[{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC] {msg}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    tok = ROOT / "token_manage.json"
    # Request the scopes explicitly rather than trusting the file's "scopes" label:
    # older scripts re-save token_manage.json with a narrower list (2026-09-17 it was
    # found saying only youtube.force-ssl) even though the grant itself still has all four.
    scopes = ["https://www.googleapis.com/auth/youtube",
              "https://www.googleapis.com/auth/youtube.force-ssl"]
    return build("youtube", "v3",
                 credentials=Credentials.from_authorized_user_file(str(tok), scopes))


def rtmp_url(yt, stream_id):
    s = yt.liveStreams().list(part="cdn", id=stream_id).execute()["items"][0]
    info = s["cdn"]["ingestionInfo"]
    return f"{info['ingestionAddress']}/{info['streamName']}"


def end_broadcast(yt, bid):
    try:
        st = yt.liveBroadcasts().list(part="status", id=bid).execute()["items"][0]["status"]
        if st.get("lifeCycleStatus") == "live":
            yt.liveBroadcasts().transition(broadcastStatus="complete", id=bid,
                                           part="status").execute()
            log("broadcast transitioned to complete")
        else:
            log(f"broadcast status is {st.get('lifeCycleStatus')} — not ending it")
    except Exception as e:
        log(f"could not end broadcast: {str(e)[:200]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", required=True, choices=["test", "main"])
    ap.add_argument("--duration", type=float, default=0,
                    help="seconds to stream (default: the whole plan)")
    ap.add_argument("--now", action="store_true",
                    help="start immediately instead of waiting for the scheduled time")
    args = ap.parse_args()

    import shutil
    if os.environ.get("STUDIO_CAFFEINATED") != "1" and shutil.which("caffeinate"):
        os.environ["STUDIO_CAFFEINATED"] = "1"
        os.execvp("caffeinate", ["caffeinate", "-dimsu", sys.executable, *sys.argv])

    state = json.loads((OUT / "state.json").read_text())
    plan = json.loads((OUT / "plan.json").read_text())
    b = state["broadcasts"][args.kind]
    bid = b["id"]
    total = args.duration or plan["total"]
    start = (datetime.now(timezone.utc) if args.now
             else datetime.fromisoformat(b["start"].replace("Z", "+00:00")))
    log(f"{args.kind} broadcast {bid}: {total / 3600:.2f} h from {start:%Y-%m-%d %H:%M} UTC")

    yt = client()
    # Wait in short slices against the WALL clock. On macOS time.sleep() runs on a
    # clock that pauses while the machine sleeps, so one long sleep would start the
    # stream late by however long the computer dozed — checking every 30 s cannot drift.
    wait = (start - datetime.now(timezone.utc)).total_seconds() - 5
    if wait > 0:
        log(f"waiting {wait / 60:.0f} min for the start time")
        while (start - datetime.now(timezone.utc)).total_seconds() > 5:
            left = (start - datetime.now(timezone.utc)).total_seconds() - 5
            time.sleep(max(1, min(30, left)))

    attempts = 0
    while True:
        elapsed = max(0.0, (datetime.now(timezone.utc) - start).total_seconds())
        remaining = total - elapsed
        if remaining <= 5:
            break
        attempts += 1
        try:
            url = rtmp_url(yt, state["stream_id"])
        except Exception as e:
            log(f"could not read stream key ({str(e)[:120]}); retrying in 15 s")
            time.sleep(15)
            continue
        log(f"connecting (attempt {attempts}) at +{elapsed / 60:.1f} min, {remaining / 60:.1f} min left")
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
               "-re", "-ss", f"{elapsed:.2f}", "-f", "concat", "-safe", "0",
               "-i", str(OUT / "stream_list.txt"),
               "-re", "-ss", f"{elapsed:.2f}", "-i", str(OUT / "stream_audio.m4a"),
               "-map", "0:v", "-map", "1:a", "-c", "copy", "-t", f"{remaining:.2f}",
               "-flvflags", "no_duration_filesize", "-f", "flv", url]
        rc = subprocess.run(cmd, stderr=subprocess.PIPE, text=True)
        # ffmpeg errors name the output URL, and the URL contains the stream key.
        # Redact it before anything reaches the log file or the terminal.
        safe = (rc.stderr or "").replace(url, "rtmp://<redacted>")
        key = url.rsplit("/", 1)[-1]
        if key:
            safe = safe.replace(key, "<key>")
        err = safe.strip().splitlines()[-1:] if safe.strip() else []
        if rc.returncode == 0 and total - (datetime.now(timezone.utc) - start).total_seconds() <= 5:
            break
        log(f"stream stopped (exit {rc.returncode}) {err[0][:160] if err else ''} — reconnecting in 5 s")
        time.sleep(5)

    log("plan finished")
    end_broadcast(yt, bid)


if __name__ == "__main__":
    main()
