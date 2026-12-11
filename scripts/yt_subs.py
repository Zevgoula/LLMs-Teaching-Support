import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "subs.log"

from youtube_transcript_api import (
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    YouTubeTranscriptApi,
)

LANGUAGES = ["el", "en"]  # Greek first, then English as fallback
POLL_SECONDS = 2 * 60          # check every 2 minutes
TIMEOUT_SECONDS = 3 * 60 * 60  # give up after 3 hours
OUTPUT_FILE = "yt_transcript.txt"


def read_video_id(path="yt_video_id.txt"):
    with open(path, "r", encoding="utf-8") as f:
        video_id = f.read().strip()
    if not video_id:
        raise ValueError(f"{path} is empty. Please upload a video first.")
    return video_id

def fetch_if_ready(ytt, video_id):
    transcript_list = ytt.list(video_id)
    try:
        transcript = transcript_list.find_generated_transcript(LANGUAGES)
    except NoTranscriptFound:
        transcript = transcript_list.find_manually_created_transcript(LANGUAGES)
    return transcript.fetch()


def is_still_processing(exc):
    return "processing this video" in str(exc).lower()

def log(message):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def reset_log():
    LOG_FILE.write_text("", encoding="utf-8")


def main():
    reset_log()
    video_id = read_video_id()
    ytt = YouTubeTranscriptApi()
    deadline = time.monotonic() + TIMEOUT_SECONDS

    while True:
        try:
            entries = fetch_if_ready(ytt, video_id)
            with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
                for entry in entries:
                    f.write(entry.text + "\n")
            log(f"Transcript saved to {OUTPUT_FILE}")
            return
        except (IpBlocked, RequestBlocked):
            log("YouTube is blocking requests from this IP. Stopping.")
            return
        except Exception as e:
            if is_still_processing(e):
                log("Video still processing, checking again later...")
            elif isinstance(e, TranscriptsDisabled) and not is_still_processing(e):
                # Only stop when the video has finished processing
                log("Transcripts are disabled for this video. Stopping.")
                return
            else:
                log(f"Temporary error, will retry: {e}")

        if time.monotonic() > deadline:
            log("Timed out waiting for captions.")
            return
        time.sleep(POLL_SECONDS)

if __name__ == "__main__":
    main()