import json
import time
from datetime import datetime
from pathlib import Path

from youtube_transcript_api import (
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    YouTubeTranscriptApi,
)

ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "subs.log"
VIDEO_IDS_PATH = ROOT / "data" / "user_files" / "audio" / "video_ids.json"
OUTPUT_FILE = VIDEO_IDS_PATH.parent / "yt_transcript.txt"

LANGUAGES = ["el", "en"]  # Greek first, then English as fallback


def log(message):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def fetch_text(ytt, video_id):
    transcript_list = ytt.list(video_id)
    try:
        transcript = transcript_list.find_generated_transcript(LANGUAGES)
    except NoTranscriptFound:
        transcript = transcript_list.find_manually_created_transcript(LANGUAGES)
    return " ".join(s.text for s in transcript.fetch())


def main():
    LOG_FILE.write_text("", encoding="utf-8")
    entries = sorted(json.loads(VIDEO_IDS_PATH.read_text(encoding="utf-8")),
                     key=lambda e: e["part"])
    ytt = YouTubeTranscriptApi()

    with open(OUTPUT_FILE, "w", encoding="utf-8") as out:
        for entry in entries:
            part, vid = entry["part"], entry["video_id"]
            try:
                text = fetch_text(ytt, vid)
                log(f"part {part:02d}: transcript fetched.")
            except (IpBlocked, RequestBlocked):
                log("Blocked by YouTube. Stopping.")
                text = "[blocked]"
                out.write(f"=== part_{part:02d} ({entry['url']}) ===\n{text}\n\n")
                break
            except (TranscriptsDisabled, NoTranscriptFound) as exc:
                log(f"part {part:02d}: no transcript ({exc.__class__.__name__}).")
                text = "[transcript unavailable]"
            except Exception as exc:
                log(f"part {part:02d}: error: {exc}")
                text = "[error]"
            out.write(f"=== part_{part:02d} ({entry['url']}) ===\n{text}\n\n")

    log(f"Wrote {OUTPUT_FILE}")


if __name__ == "__main__":
    main()