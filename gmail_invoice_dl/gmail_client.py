"""Gmail からメールを検索し、本文・添付・リンクを取り出す。"""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass, field
from email.utils import parseaddr


@dataclass
class Attachment:
    filename: str
    attachment_id: str


@dataclass
class Mail:
    message_id: str
    subject: str
    sender: str  # メールアドレス部分のみ
    date: str  # YYYYMMDD
    body_html: str = ""
    body_text: str = ""
    attachments: list[Attachment] = field(default_factory=list)


def search_messages(service, query: str, max_results: int = 100) -> list[str]:
    """クエリに一致するメッセージ ID の一覧を返す（新しい順）。"""
    ids: list[str] = []
    page_token = None
    while True:
        resp = (
            service.users()
            .messages()
            .list(userId="me", q=query, maxResults=min(max_results - len(ids), 100), pageToken=page_token)
            .execute()
        )
        ids += [m["id"] for m in resp.get("messages", [])]
        page_token = resp.get("nextPageToken")
        if not page_token or len(ids) >= max_results:
            break
    return ids


def fetch_mail(service, message_id: str) -> Mail:
    """メッセージ本体を取得してパースする。"""
    msg = service.users().messages().get(userId="me", id=message_id, format="full").execute()
    headers = {h["name"].lower(): h["value"] for h in msg["payload"].get("headers", [])}

    _, sender_addr = parseaddr(headers.get("from", ""))
    # internalDate はエポックミリ秒
    from datetime import datetime

    date = datetime.fromtimestamp(int(msg["internalDate"]) / 1000).strftime("%Y%m%d")

    mail = Mail(
        message_id=message_id,
        subject=headers.get("subject", "(no subject)"),
        sender=sender_addr,
        date=date,
    )
    _walk_parts(msg["payload"], mail)
    return mail


def _walk_parts(part: dict, mail: Mail) -> None:
    """MIME ツリーを再帰的に辿って本文と添付を集める。"""
    mime = part.get("mimeType", "")
    body = part.get("body", {})
    filename = part.get("filename", "")

    if filename and body.get("attachmentId"):
        if filename.lower().endswith(".pdf"):
            mail.attachments.append(Attachment(filename=filename, attachment_id=body["attachmentId"]))
    elif mime == "text/html" and body.get("data"):
        mail.body_html += _decode(body["data"])
    elif mime == "text/plain" and body.get("data"):
        mail.body_text += _decode(body["data"])

    for child in part.get("parts", []):
        _walk_parts(child, mail)


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")


def download_attachment(service, message_id: str, attachment_id: str) -> bytes:
    att = (
        service.users()
        .messages()
        .attachments()
        .get(userId="me", messageId=message_id, id=attachment_id)
        .execute()
    )
    return base64.urlsafe_b64decode(att["data"])


_HREF_RE = re.compile(r'href=["\']([^"\']+)["\']', re.IGNORECASE)


def extract_links(mail: Mail, patterns: list[str]) -> list[str]:
    """本文から設定パターンに一致するリンクを優先順に抽出する。"""
    candidates: list[str] = []
    candidates += _HREF_RE.findall(mail.body_html)
    # テキスト本文の裸 URL も拾う
    candidates += re.findall(r'https?://[^\s"\'<>]+', mail.body_text)

    seen: set[str] = set()
    ordered: list[str] = []
    for pattern in patterns:
        rx = re.compile(pattern, re.IGNORECASE)
        for url in candidates:
            if url not in seen and rx.search(url):
                seen.add(url)
                ordered.append(url)
    return ordered
