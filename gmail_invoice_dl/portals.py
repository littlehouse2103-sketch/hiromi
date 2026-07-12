"""ログインが必要な会員ページ（ポータル）から請求書 PDF を取得する。

ラディックスの「お取引企業様専用ページ」や中部電力ミライズの ClubKatene の
ように、メールのリンク先が「ログイン → 明細ページ → PDF」という構成の
サイトに対応する。

使い方:
    python -m gmail_invoice_dl.portals --setup <name>   # 初回: ブラウザを開いて手動ログイン
    python -m gmail_invoice_dl.portals                  # 全ポータルから請求書を回収

ログイン情報は portals.yaml（.gitignore 済み・PC 内のみ）に保存する。
ログイン後のセッション（Cookie）は .state/sessions/<name>.json に保存され、
有効なうちは再ログイン不要。切れていれば ID/パスワードで自動ログインする。
"""

from __future__ import annotations

import argparse
import datetime
import os
import re
import sys
from pathlib import Path

import yaml

from .downloader import PDF_MAGIC, USER_AGENT

PORTALS_FILE = os.environ.get("PORTALS_CONFIG", "portals.yaml")
SESSION_DIR = Path(".state/sessions")


def load_portals(path: str = PORTALS_FILE) -> list[dict]:
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"{path} が見つかりません。portals.yaml.example をコピーして"
            "ログイン情報を記入してください。"
        )
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    return cfg.get("portals", [])


def session_file(name: str) -> Path:
    return SESSION_DIR / f"{name}.json"


def setup_manual_login(portal: dict, timeout: int = 300) -> None:
    """ブラウザを表示して手動ログインしてもらい、セッションを保存する。

    2段階認証や画像認証があるサイトでも、初回だけ人間がログインすれば
    以降はセッション再利用＋自動ログインで回る。
    """
    from playwright.sync_api import sync_playwright

    name = portal["name"]
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, executable_path=os.environ.get("CHROMIUM_PATH"))
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()
        page.goto(portal["login_url"])
        print(f"[{name}] ブラウザでログインしてください。")
        print("ログインが完了して明細ページ等が表示されたら、このターミナルで Enter を押してください。")
        input()
        context.storage_state(path=str(session_file(name)))
        browser.close()
    print(f"[{name}] セッションを保存しました: {session_file(name)}")


def _try_auto_login(page, portal: dict) -> None:
    """ログインフォームが表示されていれば ID/パスワードを入力する。"""
    pass_sel = portal.get("password_selector", 'input[type="password"]')
    if page.locator(pass_sel).count() == 0:
        return  # ログイン済み
    user = portal.get("username")
    password = portal.get("password")
    if not (user and password):
        raise RuntimeError(
            f"[{portal['name']}] セッション切れですが portals.yaml に "
            "username/password が無いため自動ログインできません。"
            "--setup で再ログインするか、認証情報を記入してください。"
        )
    user_sel = portal.get(
        "username_selector",
        'input[type="email"], input[name*="mail" i], input[name*="user" i], input[name*="id" i], input[type="text"]',
    )
    page.locator(user_sel).first.fill(user)
    page.locator(pass_sel).first.fill(password)
    submit_sel = portal.get("submit_selector", 'button[type="submit"], input[type="submit"]')
    page.locator(submit_sel).first.click()
    page.wait_for_load_state("networkidle")


def _fetch_pdf_links(page) -> bytes | None:
    """表示中のページにある .pdf リンクを試す。"""
    from urllib.parse import urljoin

    for a in page.locator('a[href*=".pdf"]').all()[:5]:
        href = a.get_attribute("href")
        if not href:
            continue
        resp = page.request.get(urljoin(page.url, href))
        if resp.body()[:4] == PDF_MAGIC:
            return resp.body()
    return None


def _collect_pdf(page, portal: dict, timeout_ms: int) -> bytes | None:
    """開いているページから PDF を 1 枚取得する。"""
    # ページ内の .pdf 直リンク
    data = _fetch_pdf_links(page)
    if data:
        return data

    # ボタン/リンクの文言でクリック → ダウンロードを捕まえる
    for text in portal.get("click_texts", ["請求書", "明細", "ダウンロード", "PDF", "Download"]):
        locator = page.get_by_role("link", name=re.compile(re.escape(text), re.IGNORECASE)).or_(
            page.get_by_role("button", name=re.compile(re.escape(text), re.IGNORECASE))
        )
        for i in range(min(locator.count(), 3)):
            try:
                with page.expect_download(timeout=timeout_ms) as dl_info:
                    locator.nth(i).click()
                path = dl_info.value.path()
                return Path(path).read_bytes()
            except Exception:
                # ダウンロードでなく画面遷移だったかもしれない。その先の PDF リンクを再探索。
                data = _fetch_pdf_links(page)
                if data:
                    return data
    return None


def run_portal(portal: dict, save_dir: Path, timeout: int = 45) -> Path | None:
    """1 つのポータルにログインして請求書 PDF を保存する。"""
    from playwright.sync_api import sync_playwright

    name = portal["name"]
    timeout_ms = timeout * 1000
    state = str(session_file(name)) if session_file(name).exists() else None

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_PATH"))
        try:
            context = browser.new_context(user_agent=USER_AGENT, storage_state=state, accept_downloads=True)
            page = context.new_page()
            page.goto(portal.get("invoice_url") or portal["login_url"], timeout=timeout_ms)
            page.wait_for_load_state("networkidle")

            _try_auto_login(page, portal)

            # ログイン後、明細ページ URL が別で指定されていれば移動
            if portal.get("invoice_url"):
                page.goto(portal["invoice_url"], timeout=timeout_ms)
                page.wait_for_load_state("networkidle")

            data = _collect_pdf(page, portal, timeout_ms)
            if not data:
                print(f"[{name}] PDF が見つかりませんでした。サイト構成が変わったか、"
                      "click_texts の調整が必要かもしれません。")
                return None

            SESSION_DIR.mkdir(parents=True, exist_ok=True)
            context.storage_state(path=str(session_file(name)))  # セッション更新

            today = datetime.date.today().strftime("%Y%m%d")
            save_dir.mkdir(parents=True, exist_ok=True)
            path = save_dir / f"{today}_{name}.pdf"
            n = 2
            while path.exists():
                path = save_dir / f"{today}_{name}_{n}.pdf"
                n += 1
            path.write_bytes(data)
            print(f"[{name}] 保存: {path}")
            return path
        finally:
            browser.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="会員ページから請求書 PDF を取得する")
    parser.add_argument("--setup", metavar="NAME", help="指定ポータルに手動ログインしてセッションを保存")
    parser.add_argument("--save-dir", default="./invoices")
    parser.add_argument("names", nargs="*", help="対象ポータル名（省略時は全部）")
    args = parser.parse_args()

    portals = load_portals()
    by_name = {pt["name"]: pt for pt in portals}

    if args.setup:
        if args.setup not in by_name:
            print(f"ポータル '{args.setup}' が portals.yaml にありません。定義済み: {list(by_name)}")
            return 1
        setup_manual_login(by_name[args.setup])
        return 0

    targets = [by_name[n] for n in args.names] if args.names else portals
    ok = 0
    for portal in targets:
        try:
            if run_portal(portal, Path(args.save_dir)):
                ok += 1
        except Exception as e:
            print(f"[{portal['name']}] エラー: {e}")
    print(f"\n完了: {ok}/{len(targets)} 件のポータルから PDF を取得しました")
    return 0


if __name__ == "__main__":
    sys.exit(main())
