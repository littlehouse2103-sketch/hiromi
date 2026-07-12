"""エントリポイント: Gmail を検索し、請求書 PDF を保存する。

使い方:
    python -m gmail_invoice_dl.main            # config.yaml を使って実行
    python -m gmail_invoice_dl.main --dry-run  # 保存せず対象メールの確認のみ
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

from . import auth, downloader, gmail_client


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_state(path: Path) -> set[str]:
    if path.exists():
        return set(json.loads(path.read_text()))
    return set()


def save_state(path: Path, ids: set[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(ids), indent=1))


def sender_allowed(sender: str, allowed: list[str]) -> bool:
    if not allowed:
        return True
    sender = sender.lower()
    return any(sender.endswith(a.lower()) if a.startswith("@") else sender == a.lower() for a in allowed)


def safe_filename(text: str, limit: int = 60) -> str:
    text = re.sub(r'[\\/:*?"<>|\s]+', "_", text).strip("_")
    return text[:limit] or "invoice"


def unique_path(directory: Path, name: str) -> Path:
    path = directory / f"{name}.pdf"
    n = 2
    while path.exists():
        path = directory / f"{name}_{n}.pdf"
        n += 1
    return path


def process_mail(service, mail: gmail_client.Mail, cfg: dict, save_dir: Path, dry_run: bool) -> int:
    """1通のメールから請求書 PDF を保存する。保存件数を返す。"""
    saved = 0
    base = f"{mail.date}_{safe_filename(mail.sender.split('@')[-1])}_{safe_filename(mail.subject)}"

    # 1. 添付 PDF
    for att in mail.attachments:
        if dry_run:
            print(f"    [dry-run] 添付: {att.filename}")
            saved += 1
            continue
        data = gmail_client.download_attachment(service, mail.message_id, att.attachment_id)
        path = unique_path(save_dir, f"{base}_{safe_filename(Path(att.filename).stem)}")
        path.write_bytes(data)
        print(f"    保存: {path}")
        saved += 1

    if saved:
        return saved  # 添付があればリンクは辿らない

    # 2. 本文リンクを辿る
    dl_cfg = cfg["download"]
    links = gmail_client.extract_links(mail, dl_cfg["link_patterns"])[: dl_cfg["max_links_per_message"]]
    for url in links:
        if dry_run:
            print(f"    [dry-run] リンク: {url[:100]}")
            continue
        print(f"    リンクを辿る: {url[:100]}")
        data = downloader.try_direct_download(url, timeout=dl_cfg["page_timeout"])
        if data is None:
            data = downloader.try_browser_download(
                url, dl_cfg["click_texts"], timeout=dl_cfg["page_timeout"]
            )
        if data:
            path = unique_path(save_dir, base)
            path.write_bytes(data)
            print(f"    保存: {path}")
            saved += 1
            break  # 1通につき1枚取れれば十分
        print("    → PDF を取得できず")
    return saved


def main() -> int:
    parser = argparse.ArgumentParser(description="Gmail から請求書 PDF をダウンロードする")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--dry-run", action="store_true", help="保存せず対象の確認のみ")
    parser.add_argument("--max", type=int, default=100, help="検索するメールの最大数")
    args = parser.parse_args()

    cfg = load_config(args.config)
    save_dir = Path(cfg["download"]["save_dir"])
    save_dir.mkdir(parents=True, exist_ok=True)
    state_path = Path(cfg["state"]["file"])
    processed = load_state(state_path)

    service = auth.get_gmail_service()
    ids = gmail_client.search_messages(service, cfg["gmail"]["query"], max_results=args.max)
    skipped = sum(1 for i in ids if i in processed)
    print(f"検索ヒット: {len(ids)} 件（うち処理済み {skipped} 件はスキップ）")

    total = 0
    for mid in ids:
        if mid in processed:
            continue
        mail = gmail_client.fetch_mail(service, mid)
        if not sender_allowed(mail.sender, cfg["gmail"]["allowed_senders"]):
            continue
        print(f"■ {mail.date} {mail.sender}: {mail.subject}")
        n = process_mail(service, mail, cfg, save_dir, args.dry_run)
        total += n
        if not args.dry_run:
            processed.add(mid)
            save_state(state_path, processed)  # 逐次保存（途中で落ちても再処理しない）

    print(f"\n完了: {total} 件の PDF を{'確認' if args.dry_run else '保存'}しました → {save_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
