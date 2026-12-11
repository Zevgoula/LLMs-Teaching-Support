import os
import requests

from pathlib import Path

project_root = Path(__file__).resolve().parent
api_key_path = project_root / "myenv" / "api_key_openrouter"/"api_key.txt"

openrouter_api_key = api_key_path.read_text(encoding="utf-8").strip()

if not openrouter_api_key:
    raise ValueError(f"OpenRouter API key is empty in {api_key_path}")

"""
# To check if the api key is valid + how many models/requests are available.

response = requests.get(
    "https://openrouter.ai/api/v1/key",
    headers={"Authorization": f"Bearer {API_KEY}"},
    timeout=30,
)
print(response.json())

"""
import os
import json
import base64
import mimetypes
import requests

API_KEY = os.environ.get("OPENROUTER_API_KEY")
FOLDER = r"tests\out\lecture_01\render"
OUTPUT_JSON = r"tests\out\lecture_01\descriptions.json"

IMAGE_EXTENSIONS = {".png", ".jpg"}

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

def encode_image(path):
    mime_type = mimetypes.guess_type(path)[0] or "image/png"
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return f"data:{mime_type};base64,{b64}"


def describe_image(path):
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "openrouter/free",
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
    return response.json()["choices"][0]["message"]["content"]


def main():
    results = []
    files = sorted(
        f for f in os.listdir(FOLDER)
        if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS
    )

    for name in files:
        full_path = os.path.join(FOLDER, name)
        print(f"Processing {name}...")
        try:
            description = describe_image(full_path)
        except Exception as e:
            description = f"ERROR: {e}"

        results.append({
            "img_number": name,
            "description": description,
        })

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"Done. Saved {len(results)} entries to {OUTPUT_JSON}")


if __name__ == "__main__":
    main()
