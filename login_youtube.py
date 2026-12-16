from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

ROOT = Path(__file__).resolve().parent
CLIENT_PATH = ROOT / "client.json"
TOKEN_PATH = ROOT / "token.json"

print("Client file:", CLIENT_PATH, CLIENT_PATH.exists())
print("Token file before login:", TOKEN_PATH, TOKEN_PATH.exists())

flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_PATH), SCOPES)
creds = flow.run_local_server(port=0, prompt="consent")

TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
print("Saved token to:", TOKEN_PATH)
print("Scopes:", creds.scopes)