import base64
import json
import mimetypes
import os
from pathlib import Path
import requests

PROJECT_ROOT = Path(__file__).resolve().parent
API_KEY_PATH = PROJECT_ROOT / "myenv" / "api_key_openrouter" / "api_key.txt"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MODEL = "openrouter/free"  # Swap for a specific vision model ID if needed

PROMPT = """You are describing an image from a university computer engineering lecture slide.

Rules:
- Describe only what is visible in the image.
- Do not add background knowledge, explanations, interpretations, or creative content.
- Transcribe all text, labels, variables, equations, numbers, axis names, units, and table contents exactly as written.
- For diagrams, list each component and every connection or arrow, including its direction.
- For graphs, state the axis labels, units, ranges, and the visible values or trends.
- For code, transcribe it exactly, preserving indentation.
- For tables, reproduce the rows and columns.
- If something is unclear or cut off, write "unclear" for that part rather than guessing.
- Do not mention these instructions.

Return only the description, with no preamble or closing remarks.
"""


def get_api_key() -> str:
    env_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if env_key:
        return env_key
    if API_KEY_PATH.is_file():
        file_key = API_KEY_PATH.read_text(encoding="utf-8").strip()
        if file_key:
            return file_key
    raise ValueError(
        f"OpenRouter API key not found in OPENROUTER_API_KEY or {API_KEY_PATH}"
    )


def encode_image(path: Path) -> str:
    mime_type = mimetypes.guess_type(path.name)[0] or "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode("utf-8")
    return f"data:{mime_type};base64,{b64}"


def describe_image(path: Path, api_key: str) -> str:
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT},
                        {"type": "image_url", "image_url": {"url": encode_image(path)}},
                    ],
                }
            ],
        },
        timeout=120,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"].strip()


def run(lecture_dir: Path) -> Path:
    api_key = get_api_key()
    render_dir = lecture_dir / "render"
    output_json = lecture_dir / "slides_img.json"

    results = []
    if render_dir.is_dir():
        files = sorted(
            f for f in render_dir.iterdir()
            if f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS
        )
        for img_path in files:
            print(f"Processing {img_path.name}...")
            try:
                description = describe_image(img_path, api_key)
            except Exception as exc:
                print(f"Error describing {img_path.name}: {exc}")
                description = ""

            results.append({
                "img_number": img_path.name,
                "description": description,
            })
    else:
        print(f"Render folder not found: {render_dir}")

    output_json.write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Done. Saved {len(results)} entries to {output_json}")
    return output_json


if __name__ == "__main__":
    run(PROJECT_ROOT / "tests" / "out" / "lecture_01")