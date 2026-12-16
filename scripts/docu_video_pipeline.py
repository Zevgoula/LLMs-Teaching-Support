"""WAV -> MP4 -> YouTube upload."""

import argparse
import json
import re
import subprocess
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

import imageio_ffmpeg
import shutil
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))
from config import USER_FILES_DIR

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

CLIENT_PATH = ROOT / "client.json"
TOKEN_PATH = ROOT / "token.json"
VIDEO_IDS_PATH = USER_FILES_DIR / "audio" / "video_ids.json"
TITLE_PART_RE = re.compile(r"\bpart_(\d+)\b", re.IGNORECASE)


def wav_duration_seconds(path):
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / wf.getframerate()


def convert_wav_to_mp4(audio_path, image_path, output_dir):
    """Static image + audio -> small MP4, trimmed to the exact audio length."""
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / (Path(audio_path).stem + ".mp4")
    audio_duration = wav_duration_seconds(audio_path)

    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(), "-y",
        "-loop", "1", "-framerate", "1", "-i", str(image_path),
        "-i", str(audio_path),
        "-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage",
        "-crf", "40", "-pix_fmt", "yuv420p",
        "-vf", "scale=320:180:force_original_aspect_ratio=decrease,"
               "pad=320:180:(ow-iw)/2:(oh-ih)/2",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        "-r", "1",
        "-t", f"{audio_duration:.3f}",
        str(output_path),
    ]
    subprocess.run(cmd, check=True)
    print(f"wav -> mp4 conversion complete: {output_path}")
    return output_path


def get_youtube():
    """Log in with the required scopes. Re-authorizes if the stored token lacks them."""
    creds = None
    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
        print(f"Loaded credentials from {TOKEN_PATH}")

    if creds and not set(SCOPES).issubset(set(creds.scopes or [])):
        print("Stored token is missing required scopes; re-authorizing.")
        creds = None

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            print("Refreshed credentials")
        except RefreshError:
            creds = None

    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_PATH), SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent")
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
        print(f"Saved new credentials to {TOKEN_PATH}")

    return build("youtube", "v3", credentials=creds)


def upload_video(youtube, video_path, title, description, privacy="unlisted"):
    body = {
        "snippet": {"title": title, "description": description, "categoryId": "22"},
        "status": {"privacyStatus": privacy},
    }
    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"Upload {int(status.progress() * 100)}%")
    return response["id"]


def fetch_video_title(youtube, video_id, attempts=3, delay=5):
    """Read back the title YouTube stored. Retries because new videos can take a moment to appear."""
    for attempt in range(attempts):
        resp = youtube.videos().list(part="snippet", id=video_id).execute()
        items = resp.get("items", [])
        if items:
            return items[0]["snippet"]["title"]
        if attempt < attempts - 1:
            time.sleep(delay)
    raise RuntimeError(f"Video {video_id} not found on YouTube after {attempts} attempts.")


def part_number_from_title(title):
    """Return the part number named in the title, or raise if there isn't exactly one."""
    matches = TITLE_PART_RE.findall(title)
    if len(matches) != 1:
        raise RuntimeError(f"Expected one 'part_NN' in title, got: {title!r}")
    return int(matches[0])


def reset_lecture_outputs():
    """Clear the previous lecture's IDs, transcript, and subtitle cache."""
    audio_dir = VIDEO_IDS_PATH.parent
    for path in (VIDEO_IDS_PATH, audio_dir / "yt_transcript.txt"):
        path.unlink(missing_ok=True)
    shutil.rmtree(audio_dir / "subs", ignore_errors=True)

def save_video_id(part_num, video_id, title):
    """Store the entry keyed only by the part number read from the title."""
    VIDEO_IDS_PATH.parent.mkdir(parents=True, exist_ok=True)

    entry = {
        "part": part_num,
        "title": title,
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
    }

    entries = []
    if VIDEO_IDS_PATH.exists():
        entries = json.loads(VIDEO_IDS_PATH.read_text(encoding="utf-8"))

    entries = [e for e in entries if e["part"] != part_num]  # re-runs replace, not duplicate
    entries.append(entry)
    entries.sort(key=lambda e: e["part"])

    tmp_path = VIDEO_IDS_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp_path.replace(VIDEO_IDS_PATH)


def main():
    p = argparse.ArgumentParser(description="Turn a WAV recording into a YouTube video.")
    p.add_argument("audio", type=Path, nargs="?",
                   default=USER_FILES_DIR / "audio" / "avouris-mathesis.wav",
                   help="Path to a .wav file (default: %(default)s)")
    p.add_argument("--image", type=Path, default=ROOT / "cover.png")
    p.add_argument("--title", default=None,
                   help="Video title (default: 'Recording - <file stem>')")
    p.add_argument("--description", default="Test description")
    p.add_argument("--privacy", choices=["public", "unlisted", "private"], default="unlisted")
    args = p.parse_args()

    if not args.audio.exists():
        p.error(f"Audio file not found: {args.audio}")
    if not args.image.exists():
        p.error(f"Cover image not found: {args.image}")

    # The title must contain part_NN, because that is how the part is identified later.
    if args.title is None:
        args.title = f"Recording - {args.audio.stem}"

    video = convert_wav_to_mp4(args.audio, args.image, USER_FILES_DIR / "video")
    youtube = get_youtube()
    video_id = upload_video(youtube, video, args.title, args.description, args.privacy)

    # The only source of the part number is the title YouTube stored.
    title_on_yt = fetch_video_title(youtube, video_id)
    part_num = part_number_from_title(title_on_yt)
    if "part_01" in args.audio.name:
        reset_lecture_outputs()
    save_video_id(part_num, video_id, title_on_yt)
    print(f"Part {part_num}: https://www.youtube.com/watch?v={video_id}")

    subs_script = Path(__file__).resolve().parent / "yt_subs.py"
    subprocess.Popen(
        [sys.executable, "-u", str(subs_script)],
        cwd=str(ROOT),
        stdin=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    print("Started subtitle fetch in the background.")


if __name__ == "__main__":
    main()