# hiromi

このリポジトリは以下を含む作業用リポジトリです。

- **Gmail 請求書ダウンローダー**（下記）
- **Taste Skill（デザインスキル集）**: HP改善・SNS・チラシ制作などで AIっぽい安っぽいUIを避けるためのスキル群を `.claude/skills/` に導入済み。詳細は [`.claude/skills/README.md`](.claude/skills/README.md) を参照。

---

# Gmail 請求書ダウンローダー

Gmail に届いた請求書メールを自動で見つけて、**リンクを踏んで PDF をダウンロードして保存**するツールです。

## 仕組み

```
Gmail API で検索 → メールを解析 →
  ├─ 添付 PDF あり → そのまま保存
  └─ 本文にリンク → ① 直接 GET して PDF なら保存
                     ② ダメなら Playwright でページを開き
                        「ダウンロード」ボタンをクリックして保存
```

- 保存先: `invoices/`（設定変更可）
- ファイル名: `日付_差出人ドメイン_件名.pdf`
- 処理済みメールは `.state/processed_ids.json` に記録され、二重取得しません
- Gmail への権限は **読み取り専用**（メールの削除・送信は不可能な権限）

## セットアップ（初回のみ）

### 1. Google Cloud で Gmail API を有効化

1. [Google Cloud Console](https://console.cloud.google.com/) で新規プロジェクトを作成
2. 「API とサービス」→「ライブラリ」→ **Gmail API** を有効化
3. 「認証情報」→「認証情報を作成」→「OAuth クライアント ID」
   - 同意画面の設定を求められたら: User Type = **外部**、テストユーザーに自分の Gmail アドレス（littlehouse2103@gmail.com）を追加
   - アプリケーションの種類 = **デスクトップアプリ**
4. 作成したクライアント ID の JSON をダウンロードし、このリポジトリ直下に `credentials.json` という名前で置く

### 2. 依存パッケージのインストール

```bash
pip install -r requirements.txt
playwright install chromium
```

## 使い方

```bash
# まずは対象メールの確認だけ（何も保存しない）
python -m gmail_invoice_dl.main --dry-run

# 本実行
python -m gmail_invoice_dl.main
```

初回実行時はブラウザが開いて Google ログインを求められます。許可すると `token.json` が保存され、以降は自動です。

## 設定（config.yaml）

| 項目 | 説明 |
|---|---|
| `gmail.query` | Gmail の検索クエリ（Gmail の検索窓と同じ書式） |
| `gmail.allowed_senders` | 差出人の許可リスト。`@stripe.com` のようにドメイン指定も可 |
| `download.save_dir` | PDF の保存先 |
| `download.link_patterns` | 本文から拾うリンクの正規表現（優先順） |
| `download.click_texts` | リンク先ページで探すダウンロードボタンの文言 |

例: 特定サービスの請求書だけに絞る場合

```yaml
gmail:
  query: 'from:invoice@example.com newer_than:90d'
```

## 定期実行

cron に登録すれば毎日自動で新着請求書を回収できます。

```cron
0 9 * * * cd /path/to/hiromi && python -m gmail_invoice_dl.main >> invoice_dl.log 2>&1
```

## 注意

- `credentials.json` と `token.json` は**絶対にコミットしない**でください（`.gitignore` 済み）
- ログインが必要な会員ページの先にある請求書は、初回のみ手動ログインが必要になる場合があります
