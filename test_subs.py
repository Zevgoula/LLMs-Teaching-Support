import sys
from youtube_transcript_api import YouTubeTranscriptApi

# Pass a video ID or full YouTube URL on the command line, or edit VIDEO_ID below.
DEFAULT_VIDEO_ID = "RvRKT-jXvko"
LANGUAGES = ["en", "el"]  # preferred language codes in order
OUTPUT_FILE = "transcript.txt"


def extract_video_id(value: str) -> str:
    value = value.strip()
    if "v=" in value:
        return value.split("v=", 1)[1].split("&", 1)[0]
    if "youtu.be/" in value:
        return value.split("youtu.be/", 1)[1].split("?", 1)[0]
    return value


def main() -> None:
    raw_arg = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_VIDEO_ID
    video_id = extract_video_id(raw_arg)

    ytt = YouTubeTranscriptApi()
    fetched = ytt.fetch(video_id, languages=LANGUAGES)
    lines = [snippet.text.strip() for snippet in fetched if snippet.text.strip()]

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"Saved {len(lines)} lines to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()