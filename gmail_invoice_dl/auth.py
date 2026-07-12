"""Gmail API の OAuth 認証まわり。

初回実行時にブラウザが開き Google アカウントの許可を求めます。
許可後は token.json にリフレッシュトークンが保存され、以降は自動更新されます。
"""

from __future__ import annotations

import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# 読み取り専用スコープ。メールの改変・送信は一切できない権限にとどめる。
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

CREDENTIALS_FILE = os.environ.get("GMAIL_CREDENTIALS", "credentials.json")
TOKEN_FILE = os.environ.get("GMAIL_TOKEN", "token.json")


def get_gmail_service():
    """認証済みの Gmail API クライアントを返す。"""
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                raise FileNotFoundError(
                    f"{CREDENTIALS_FILE} が見つかりません。"
                    "Google Cloud Console で OAuth クライアント ID（デスクトップアプリ）を作成し、"
                    "credentials.json をこのディレクトリに置いてください。"
                    "手順は README.md を参照。"
                )
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)
