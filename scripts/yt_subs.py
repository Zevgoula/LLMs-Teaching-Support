import json
import re
import time
from datetime import datetime
from pathlib import Path

from docu_video_pipeline import get_youtube, VIDEO_IDS_PATH

ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "subs.log"
OUTPUT_FILE = VIDEO_IDS_PATH.parent / "yt_transcript.txt"
CACHE_DIR = VIDEO_IDS_PATH.parent / "subs"

LANGUAGES = ["el", "en"]
POLL_SECONDS = 2 * 60
TIMEOUT_SECONDS = 1 * 60 * 60   # give up on a part after 1 hour
TIMESTAMP_RE = re.compile(r"^\d+$|-->")
CUE_TIMING_RE = re.compile(r"\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->")


def srt_to_lines(raw):
    """Turn SRT bytes into one line per cue, like YouTube's on-screen captions."""
    text = raw.decode("utf-8", "replace").replace("\r\n", "\n")
    cues = []
    for block in text.split("\n\n"):
        lines = [l.strip() for l in block.split("\n") if l.strip()]
        # Drop the cue index and the timing line, keep the caption text.
        lines = [l for l in lines if not l.isdigit() and not CUE_TIMING_RE.search(l)]
        if lines:
            cues.append(" ".join(lines))
    return "\n".join(cues)


def log(message):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def is_processed(youtube, video_id):
    """Cheap check (1 unit): has YouTube finished processing the upload?"""
    resp = youtube.videos().list(part="processingDetails", id=video_id).execute()
    items = resp.get("items", [])
    return bool(items) and items[0].get("processingDetails", {}).get("processingStatus") == "succeeded"


def find_asr_track(youtube, video_id):
    """Return the ASR caption track in our languages, or None (50 units)."""
    tracks = youtube.captions().list(part="snippet", videoId=video_id).execute().get("items", [])
    asr = [t for t in tracks if t["snippet"]["trackKind"] == "asr"]
    for lang in LANGUAGES:
        for t in asr:
            if t["snippet"]["language"] == lang:
                return t
    return asr[0] if asr else None


def srt_to_lines(raw):
    """Turn SRT bytes into one line per cue, like YouTube's on-screen captions."""
    text = raw.decode("utf-8", "replace").replace("\r\n", "\n")
    cues = []
    for block in text.split("\n\n"):
        lines = [l.strip() for l in block.split("\n") if l.strip()]
        # Drop the cue index and the timing line, keep the caption text.
        lines = [l for l in lines if not l.isdigit() and not CUE_TIMING_RE.search(l)]
        if lines:
            cues.append(" ".join(lines))
    return "\n".join(cues)

def wait_for_subs(youtube, video_id, part):
    """Poll until the ASR track exists, then download it once. Returns text or None."""
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            if is_processed(youtube, video_id):
                track = find_asr_track(youtube, video_id)
                if track:
                    raw = youtube.captions().download(id=track["id"], tfmt="srt").execute()
                    return srt_to_lines(raw)
                log(f"part {part:02d}: processed, captions not generated yet.")
            else:
                log(f"part {part:02d}: still processing on YouTube.")
        except Exception as exc:
            log(f"part {part:02d}: API error, will retry: {exc}")
        time.sleep(POLL_SECONDS)
    log(f"part {part:02d}: timed out.")
    return None

def last_part_number():
    """Highest part number among the part_NN.wav files in the audio folder."""
    numbers = []
    for path in VIDEO_IDS_PATH.parent.glob("part_*.wav"):
        match = re.fullmatch(r"part_(\d+)\.wav", path.name, re.IGNORECASE)
        if match:
            numbers.append(int(match.group(1)))
    return max(numbers) if numbers else None

def main():
    LOG_FILE.write_text("", encoding="utf-8")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    entries = sorted(json.loads(VIDEO_IDS_PATH.read_text(encoding="utf-8")),
                     key=lambda e: e["part"])
    youtube = get_youtube()

    texts = {}
    for entry in entries:
        part, vid = entry["part"], entry["video_id"]
        cache = CACHE_DIR / f"part_{part:02d}.txt"

        if cache.exists():  # never request the same part twice
            texts[part] = cache.read_text(encoding="utf-8")
            continue

        text = wait_for_subs(youtube, vid, part)
        if text:
            cache.write_text(text, encoding="utf-8")
            texts[part] = text
            log(f"part {part:02d}: captions saved.")

    last_on_disk = last_part_number()
    missing = [e["part"] for e in entries if e["part"] not in texts]

    if last_on_disk is None or last_on_disk not in texts:
        log("Last part not finished yet, combined file not written.")
    elif missing:
        log(f"Last part is done but parts {missing} are missing, combined file not written.")
    else:
        combined = "\n".join(texts[e["part"]] for e in entries)
        OUTPUT_FILE.write_text(combined, encoding="utf-8")
        log(f"Wrote {OUTPUT_FILE}")


if __name__ == "__main__":
    main()