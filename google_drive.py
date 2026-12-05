import os
import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# Project paths
BASE_DIR = Path(__file__).resolve().parent
CREDENTIALS_FILE = BASE_DIR / "secrets" / "credentials.json"
TOKEN_FILE = BASE_DIR / "secrets" / "token.json"

# Google Drive permissions
SCOPES = ["https://www.googleapis.com/auth/drive.file"]

FOLDER_NAME = "Photobooth Photos"


def authenticate():
    """Authenticate with Google and return Drive credentials."""

    creds = None

    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())

    if not creds or not creds.valid:
        if not CREDENTIALS_FILE.exists():
            raise FileNotFoundError(f"Credentials not found: {CREDENTIALS_FILE}")

        flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)

        creds = flow.run_local_server(port=0, prompt="consent")

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(creds.to_json())
    TOKEN_FILE.chmod(0o600)

    return creds


def get_drive_service():
    """Create an authenticated Google Drive service."""

    creds = authenticate()

    return build("drive", "v3", credentials=creds)


def get_or_create_folder(service):
    """Find or create the photobooth folder."""

    results = (
        service.files()
        .list(
            q=(
                f"name='{FOLDER_NAME}' "
                "and mimeType='application/vnd.google-apps.folder' "
                "and trashed=false"
            ),
            spaces="drive",
            fields="files(id, name)",
        )
        .execute()
    )

    folders = results.get("files", [])

    if folders:
        folder_id = folders[0]["id"]
        print(f"Using existing folder: {FOLDER_NAME}")
        return folder_id

    folder_metadata = {
        "name": FOLDER_NAME,
        "mimeType": "application/vnd.google-apps.folder",
    }

    folder = (
        service.files()
        .create(
            body=folder_metadata,
            fields="id",
        )
        .execute()
    )

    print(f"Created Google Drive folder: {FOLDER_NAME}")

    return folder["id"]


def upload_photo(photo_path):
    """Upload a photo to Google Drive."""

    photo_path = Path(photo_path)

    if not photo_path.exists():
        raise FileNotFoundError(f"Photo not found: {photo_path}")

    service = get_drive_service()
    folder_id = get_or_create_folder(service)

    file_metadata = {
        "name": photo_path.name,
        "parents": [folder_id],
    }

    media = MediaFileUpload(
        str(photo_path),
        mimetype="image/jpeg",
        resumable=True,
    )

    uploaded_file = (
        service.files()
        .create(
            body=file_metadata,
            media_body=media,
            fields="id, name, webViewLink",
        )
        .execute()
    )

    print("\nPhoto uploaded successfully!")
    print(f"Name: {uploaded_file['name']}")
    print(f"File ID: {uploaded_file['id']}")
    print(f"Link: {uploaded_file.get('webViewLink', 'Unavailable')}")

    return uploaded_file


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python google_drive.py photos/example.jpg")
        sys.exit(1)

    upload_photo(sys.argv[1])
