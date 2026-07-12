# Taste Skill（AIっぽいUIを消すデザインスキル集）

このディレクトリには [Taste Skill](https://www.tasteskill.dev/) を導入しています。
Claude Code / Codex などの AI エージェントに「安っぽい・テンプレっぽい（AI slop な）UI」を
避けさせ、意図のあるレイアウト・タイポグラフィ・余白・モーションでデザインさせるための
**スキル集**です。

- 出典: https://github.com/Leonxlnx/taste-skill （MIT License、`LICENSE` を同梱）
- 導入形態: 各スキルを `.claude/skills/<スキル名>/SKILL.md` として配置
- このリポジトリで Claude Code を使うと、内容に応じて自動的に該当スキルが参照されます

## 何に使うか（このプロジェクトでの想定）

| やりたいこと | 主に使うスキル |
|---|---|
| **HP（ホームページ）の改善・作成** | `design-taste-frontend`, `redesign-existing-projects`, `high-end-visual-design`, `minimalist-ui` |
| **SNS / モバイル向けビジュアル** | `imagegen-frontend-mobile`, `brandkit` |
| **チラシ・ブランド世界観・ロゴ** | `brandkit`, `imagegen-frontend-web` |
| **デザインカンプ画像からコード化** | `image-to-code` |
| **Codex / GPT に食わせる用** | `gpt-taste` |

## スキル一覧

| スキル | 役割 |
|---|---|
| `design-taste-frontend` | メインのアンチスロップ・フロントエンド（LP / ポートフォリオ / リデザイン） |
| `design-taste-frontend-v1` | 旧バージョン（v1 挙動を明示的に使いたい場合） |
| `redesign-existing-projects` | 既存サイトを監査してからリデザイン |
| `high-end-visual-design` | ソフト / 高級感のあるビジュアル寄り |
| `minimalist-ui` | ミニマル系 UI |
| `industrial-brutalist-ui` | ブルータリスト / インダストリアル系 UI |
| `stitch-design-taste` | Stitch 系デザインテイスト |
| `brandkit` | ブランドキット・ロゴ・アイデンティティのビジュアル生成 |
| `imagegen-frontend-web` | Web セクションごとのデザイン参照画像を生成 |
| `imagegen-frontend-mobile` | モバイル向けデザイン参照画像を生成 |
| `image-to-code` | デザイン画像 → コード化 |
| `full-output-enforcement` | 出力の手抜き（laziness）を防ぐ |
| `gpt-taste` | Codex / GPT 向けのテイストスキル |

## 使い方

Claude Code はタスク内容に応じてスキルを自動で選びますが、明示したい場合は
プロンプトで指定できます。例:

- 「`design-taste-frontend` を使って、この LP の Hero セクションを作り直して」
- 「`brandkit` でチラシ用のブランドボードのイメージ方針を出して」
- 「`imagegen-frontend-mobile` で Instagram 投稿用のデザイン参照を6枚分」

## 更新

上流の更新を取り込むには次を再実行します（各スキルの `SKILL.md` が置き換わります）:

```bash
npx skills add https://github.com/Leonxlnx/taste-skill
```

（手動導入のため、取り込み後は本ディレクトリの構成に合わせて配置し直してください。）
