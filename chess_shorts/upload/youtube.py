"""YouTube Data API v3 upload, one OAuth token per language channel.

Until the Google Cloud project passes the YouTube API audit, uploads are locked to
private. Keep privacy 'private' and publish from YouTube Studio until then.
"""
from __future__ import annotations

from pathlib import Path

from ..config import ROOT

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",     # upload videos
          "https://www.googleapis.com/auth/youtube.force-ssl"]  # post the pinned comment, read the channel


def _service(client_secrets: Path, token_file: Path):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    if token_file.exists():
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            # Opens a browser: sign in and pick the language channel's Brand Account.
            flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets), SCOPES)
            creds = flow.run_local_server(port=0)
        token_file.parent.mkdir(parents=True, exist_ok=True)
        token_file.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def authorize(cfg: dict, language: str) -> str:
    """Run once per language channel to store its token."""
    yt_cfg = cfg["youtube"]
    ch = yt_cfg["channels"][language]
    svc = _service(ROOT / yt_cfg["client_secrets"], ROOT / ch["token_file"])
    me = svc.channels().list(part="snippet", mine=True).execute()
    return me["items"][0]["snippet"]["title"]


DEFAULT_FOOTER = (
    "Lines checked with the Stockfish engine; stats from real Lichess games.\n"
    "Yanni is an AI-generated presenter with an AI voice.\n\n"
    "#chess #chesstraps #shorts"
)


def full_description(script: dict, ch: dict | None = None) -> str:
    """Script description plus the channel footer (sources + AI-presenter disclosure)."""
    footer = (ch or {}).get("description_footer", DEFAULT_FOOTER)
    body = script.get("description", "").strip()
    return f"{body}\n\n{footer}".strip()[:5000]


def upload(cfg: dict, language: str, video: Path, script: dict, publish_at: str | None = None) -> str:
    from googleapiclient.http import MediaFileUpload

    yt_cfg = cfg["youtube"]
    ch = yt_cfg["channels"][language]
    svc = _service(ROOT / yt_cfg["client_secrets"], ROOT / ch["token_file"])
    title = script["title"][:100]
    if "#shorts" not in title.lower() and len(title) <= 92:
        title += " #shorts"
    status = {
        "privacyStatus": "private" if publish_at else ch.get("privacy", "private"),
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": bool(ch.get("synthetic_media", True)),  # AI presenter: disclose
    }
    if publish_at:
        status["publishAt"] = publish_at  # ISO 8601; video goes public at this time
    body = {
        "snippet": {
            "title": title,
            "description": full_description(script, ch),
            "tags": script.get("tags", [])[:15],
            "categoryId": ch.get("category_id", "20"),
            "defaultLanguage": language,
            "defaultAudioLanguage": language,
        },
        "status": status,
    }
    req = svc.videos().insert(part="snippet,status", body=body,
                              media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    video_id = resp["id"]
    if script.get("pinned_comment"):
        try:
            svc.commentThreads().insert(part="snippet", body={"snippet": {
                "videoId": video_id,
                "topLevelComment": {"snippet": {"textOriginal": script["pinned_comment"]}}}}).execute()
        except Exception:  # comments may be blocked on private videos; not fatal
            pass
    return video_id
