"""
generate_metadata.py

Generates a YouTube title, description and tags for a video using Claude.
The rules Claude follows live in channel/metadata_style.md: edit that file, not this one.

Usage:
  python execution/generate_metadata.py --theme "purple nebula" --duration 1
  python execution/generate_metadata.py --file ".tmp/final/final_01.mp4"

Output: prints JSON + saves to .tmp/metadata_<number>.json

The description is a FIXED channel template (channel/description_template.txt) with
three placeholders: {hook} (one sentence Claude writes per video), {duration_words}
("Three hours") and {channel}. Edit the template to change the description for all
future videos, then run execution/update_all_descriptions.py to push it to old ones.
"""

import os
import sys
import json
import re
import argparse
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from load_env import load_env
load_env()

import anthropic

OUTPUT_DIR = Path(__file__).parent.parent / ".tmp"
from channel_config import cfg, channel_name, config_path, claude_model
TEMPLATE_FILE = config_path("metadata.description_template", "channel/description_template.txt")

NUMBER_WORDS = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six",
                7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten", 11: "Eleven", 12: "Twelve"}


def duration_words(hours: int) -> str:
    """3 -> 'Three hours', 1 -> 'One hour'."""
    word = NUMBER_WORDS.get(hours, str(hours))
    return f"{word} hour{'s' if hours != 1 else ''}"


def build_description(hook: str, duration_hours: int) -> str:
    """Fill the fixed channel description template."""
    template = TEMPLATE_FILE.read_text(encoding="utf-8")
    return template.format(hook=hook.strip(), channel=channel_name(),
                           duration_words=duration_words(duration_hours)).strip()

def system_prompt() -> str:
    """Channel identity + the editable style guide in channel/metadata_style.md."""
    style = config_path("metadata.style_guide", "channel/metadata_style.md")
    guide = style.read_text(encoding="utf-8") if style.exists() else ""
    return (f"You write YouTube titles, description hooks and tags for {channel_name()}, "
            f"a channel about: {cfg('channel.niche', 'ambient music')}.\n"
            "Sound like a real person, not AI-generated marketing copy.\n\n"
            f"{guide}\n\n"
            "Always return valid JSON only: no markdown, no explanation outside the JSON.")



def generate_metadata(theme: str, duration_hours: int = 1, video_number: str = "",
                      is_4k: bool = True) -> dict:
    client = anthropic.Anthropic()

    number_str = f" (video #{video_number})" if video_number else ""
    prompt = f"""Generate YouTube metadata for a {channel_name()} video{number_str}.

Theme/visual: {theme}
Duration: {duration_hours} hour{"s" if duration_hours != 1 else ""}
Resolution: {"4K (2160p), so include 4K" if is_4k else "1080p, so do NOT write 4K"}

Generate:
1. title — follow the style guide's title format, max 100 chars
2. hook — the single concrete opening sentence from the style guide (no banned words)
3. tags — 20 tags as an array, a mix of broad and specific

Return ONLY this JSON structure, nothing else:
{{
  "title": "...",
  "hook": "...",
  "tags": ["...", "..."]
}}"""

    response = client.messages.create(
        model=claude_model(),
        max_tokens=1000,
        system=system_prompt(),
        messages=[{"role": "user", "content": prompt}],
    )

    text = response.content[0].text.strip()

    # Extract JSON (handles cases where model adds extra text)
    json_match = re.search(r"\{.*\}", text, re.DOTALL)
    if not json_match:
        raise ValueError(f"Could not parse JSON from response:\n{text[:300]}")

    metadata = json.loads(json_match.group())

    # Validate required keys
    for key in ("title", "hook", "tags"):
        if key not in metadata:
            raise ValueError(f"Missing key '{key}' in generated metadata")

    # Description = fixed channel template; only the hook varies per video
    metadata["description"] = build_description(metadata.pop("hook"), duration_hours)

    return metadata


def save_metadata(metadata: dict, video_number: str = "") -> Path:
    OUTPUT_DIR.mkdir(exist_ok=True)
    suffix = video_number if video_number else datetime.now().strftime("%Y%m%d-%H%M%S")
    path = OUTPUT_DIR / f"metadata_{suffix}.json"
    path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False))
    return path


def main():
    parser = argparse.ArgumentParser(description="Generate YouTube metadata for a video")
    parser.add_argument("--theme", required=True,
                        help="Video theme or visual description")
    parser.add_argument("--duration", type=int, default=1,
                        help="Video duration in hours (default: 1)")
    parser.add_argument("--file", default="",
                        help="Path to the video file (used to extract number)")
    parser.add_argument("--no-4k", action="store_true",
                        help="video is not 2160p, so the title must not say 4K")
    args = parser.parse_args()

    # Extract video number from file path if provided
    video_number = ""
    if args.file:
        match = re.search(r"(\d+)", Path(args.file).stem)
        if match:
            video_number = match.group(1).zfill(2)

    print(f"Generating metadata for: '{args.theme}' ({args.duration}hr)...")
    metadata = generate_metadata(args.theme, args.duration, video_number, not args.no_4k)

    print("\n" + "=" * 60)
    print(f"Title:\n  {metadata['title']}")
    print(f"\nDescription:\n{metadata['description']}")
    print(f"\nTags:\n  {', '.join(metadata['tags'])}")
    print("=" * 60)

    path = save_metadata(metadata, video_number)
    print(f"\nSaved: {path}")
    return metadata


if __name__ == "__main__":
    main()
