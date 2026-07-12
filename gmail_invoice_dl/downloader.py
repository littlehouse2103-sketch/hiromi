"""リンクを踏んで PDF を取得する。

戦略は 2 段構え:
  1. まず requests で直接 GET し、レスポンスが PDF ならそれで完了（速い）。
  2. PDF が返ってこない（HTML のダウンロードページ等）場合は Playwright で
     ページを開き、「ダウンロード」ボタン等をクリックして PDF を捕まえる。
"""

from __future__ import annotations

import os
import re

import requests

PDF_MAGIC = b"%PDF"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)


def _looks_like_pdf(content: bytes, content_type: str) -> bool:
    return content[:4] == PDF_MAGIC or "application/pdf" in content_type.lower()


def try_direct_download(url: str, timeout: int = 30) -> bytes | None:
    """URL を直接 GET して PDF ならバイト列を返す。違えば None。"""
    try:
        resp = requests.get(
            url,
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
            allow_redirects=True,
        )
        resp.raise_for_status()
    except requests.RequestException:
        return None
    if _looks_like_pdf(resp.content, resp.headers.get("Content-Type", "")):
        return resp.content
    return None


def try_browser_download(url: str, click_texts: list[str], timeout: int = 30) -> bytes | None:
    """Playwright でページを開き、ダウンロードボタンを押して PDF を取得する。"""
    from playwright.sync_api import sync_playwright

    timeout_ms = timeout * 1000
    # 通常は playwright install した Chromium を使う。
    # 環境に既存の Chromium がある場合は CHROMIUM_PATH で指定可能。
    exe = os.environ.get("CHROMIUM_PATH")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=exe)
        try:
            context = browser.new_context(user_agent=USER_AGENT, accept_downloads=True)
            page = context.new_page()

            # リンク自体が即ダウンロードを起こすケース
            try:
                with page.expect_download(timeout=8000) as dl_info:
                    page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
                return _read_download(dl_info.value)
            except Exception:
                pass  # ダウンロードは始まらず普通のページが開いた

            # ページが PDF ビューアを直接表示しているケース
            pdf_bytes = _pdf_from_response(page, url, timeout)
            if pdf_bytes:
                return pdf_bytes

            # ボタン/リンクを文言で探してクリック
            for text in click_texts:
                locator = page.get_by_role("link", name=re.compile(re.escape(text), re.IGNORECASE)).or_(
                    page.get_by_role("button", name=re.compile(re.escape(text), re.IGNORECASE))
                )
                if locator.count() == 0:
                    continue
                try:
                    with page.expect_download(timeout=timeout_ms) as dl_info:
                        locator.first.click()
                    return _read_download(dl_info.value)
                except Exception:
                    continue
            return None
        finally:
            browser.close()


def _read_download(download) -> bytes:
    path = download.path()
    with open(path, "rb") as f:
        return f.read()


def _pdf_from_response(page, url: str, timeout: int) -> bytes | None:
    """開いた URL のレスポンス自体が PDF だった場合に備え、再取得を試みる。"""
    try:
        resp = page.request.get(url, timeout=timeout * 1000)
        body = resp.body()
        if body[:4] == PDF_MAGIC:
            return body
    except Exception:
        pass
    return None
